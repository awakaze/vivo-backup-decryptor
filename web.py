"""
Web interface for vivo Backup Decryptor (Local GUI Version)
"""
from flask import Flask, render_template, request, jsonify
import os
import tempfile
import traceback
import sys
import webbrowser
from threading import Timer

# 新增：用于调出系统的文件选择窗口
import tkinter as tk
from tkinter import filedialog

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import decrypt
import decrypt_suite
from cryptography.exceptions import InvalidTag

if getattr(sys, 'frozen', False):
    base_dir = sys._MEIPASS
    template_folder = os.path.join(base_dir, 'templates')
    static_folder = os.path.join(base_dir, 'static')
    app = Flask(__name__, template_folder=template_folder, static_folder=static_folder)
else:
    app = Flask(__name__)

def detect_format(backup_dir):
    if os.path.isdir(os.path.join(backup_dir, 'db')):
        return 'phoneclone'
    if os.path.isfile(os.path.join(backup_dir, 'metadata')) or os.path.isdir(os.path.join(backup_dir, 'common')):
        return 'suite'
    return None

def _decrypt_phoneclone(backup_dir, output_dir):
    hash_to_path = decrypt.parse_file_index(os.path.join(backup_dir, 'db'))
    results = []
    warnings = []
    success = failed = 0
    for filename in os.listdir(backup_dir):
        filepath = os.path.join(backup_dir, filename)
        if not os.path.isfile(filepath): continue
        if len(filename) != 40 or not all(c in '0123456789abcdef' for c in filename): continue

        decrypted, ext = decrypt.decrypt_file(filepath)
        if decrypted is None:
            failed += 1
            results.append({'hash': filename, 'status': 'failed', 'size': 0})
            continue

        # 还原原始路径；索引条目可能含控制字符，必须清洗（见 decrypt.sanitize_rel_path）
        out_path = None
        original_path = hash_to_path.get(filename)
        if original_path:
            rel_path = original_path
            if rel_path.startswith('storage/emulated/0/'):
                rel_path = rel_path[len('storage/emulated/0/'):]
            rel_path = decrypt.sanitize_rel_path(rel_path)
            if rel_path:
                out_path = os.path.join(output_dir, rel_path)
        if out_path is None:
            out_path = os.path.join(output_dir, filename + ext)

        try:
            os.makedirs(os.path.dirname(out_path), exist_ok=True)
            with open(out_path, 'wb') as f:
                f.write(decrypted)
        except OSError as e:
            # 名字非法 / 路径过长等 → 回退哈希名，不让单个文件拖垮整批
            out_path = os.path.join(output_dir, filename + ext)
            try:
                with open(out_path, 'wb') as f:
                    f.write(decrypted)
                warnings.append('%s: 原名不可用，已用哈希名（%s）' % (filename, e))
            except Exception as e2:
                failed += 1
                results.append({'hash': filename, 'status': 'failed', 'size': 0})
                warnings.append('%s: 写入失败 %s' % (filename, e2))
                continue

        success += 1
        results.append({
            'hash': filename,
            'original_name': original_path or (filename + ext),
            'status': 'success',
            'size': len(decrypted),
            'type': ext,
        })
    return results, {'success': success, 'failed': failed, 'total': success + failed,
                     'index_entries': len(hash_to_path), 'warnings': warnings[:100]}

def _decrypt_suite(backup_dir, output_dir, password, salvage=False):
    if not password:
        raise ValueError('办公套件备份需要密码')
    metadata = decrypt_suite.load_metadata(backup_dir)
    try:
        K = decrypt_suite.derive_keys(password, metadata)
    except InvalidTag:
        raise ValueError('密码错误：无法解开备份内容密钥')
    results = []
    warnings = []
    ok = failed = files = 0
    for c in decrypt_suite.list_containers(backup_dir):
        # 单个容器失败不影响其余容器
        try:
            n, w, nrec, kind = decrypt_suite.decrypt_container(
                backup_dir, c, K, output_dir, salvage)
        except Exception as e:
            failed += 1
            warnings.append('容器 %s 解密失败: %s' % (c, decrypt_suite.describe_error(e)))
            continue
        ok += 1
        files += n
        results.append({'container': c, 'kind': kind, 'records': nrec, 'files': n, 'size': w})
    try:
        n, w = decrypt_suite.decrypt_auxiliary(backup_dir, output_dir, K, salvage)
        if n:
            ok += 1
            files += n
            results.append({'container': '_aux', 'kind': 'raw', 'records': n, 'files': n, 'size': w})
    except Exception as e:
        failed += 1
        warnings.append('辅助文件解密失败: %s' % decrypt_suite.describe_error(e))
    return results, {'success': ok, 'failed': failed, 'total': ok + failed,
                     'files': files, 'containers': len(results), 'warnings': warnings[:100]}

@app.route('/')
def index():
    return render_template('index.html')

# =============== 新增 API：呼出系统文件夹选择器 ===============
@app.route('/api/select_folder')
def select_folder():
    root = tk.Tk()
    root.attributes('-topmost', True)
    root.withdraw()
    folder_path = filedialog.askdirectory(title="选择你的 vivo 备份文件夹")
    root.destroy()
    return jsonify({'path': folder_path})
# ==============================================================

@app.route('/api/decrypt', methods=['POST'])
def decrypt_backup():
    # 接收前端传来的本地路径，而不是文件
    backup_dir = request.form.get('path', '').strip()
    fmt = request.form.get('format', 'auto')
    password = request.form.get('password', '')
    salvage = request.form.get('salvage') in ('1', 'true', 'on')

    if not backup_dir or not os.path.exists(backup_dir):
        return jsonify({'error': '未选择有效的备份文件夹路径'}), 400

    # 直接在原备份文件夹旁边创建一个 "_已解密" 文件夹，免去上传和打包 ZIP 的漫长等待
    output_dir = os.path.join(backup_dir, '_已解密')
    os.makedirs(output_dir, exist_ok=True)

    try:
        detected = detect_format(backup_dir)
        use_fmt = fmt if fmt != 'auto' else (detected or '')
        if not use_fmt:
            raise ValueError('无法识别备份格式：请确保选择了正确的备份根目录。该目录下应包含 db/ 或 metadata')

        if use_fmt == 'phoneclone':
            results, stats = _decrypt_phoneclone(backup_dir, output_dir)
            meta = decrypt.parse_backup_metadata(backup_dir)
        else:
            results, stats = _decrypt_suite(backup_dir, output_dir, password, salvage)
            meta = decrypt_suite.load_metadata(backup_dir)

        return jsonify({
            'success': True,
            'format': use_fmt,
            'metadata': meta,
            'stats': stats,
            'output_dir': output_dir, # 告诉前端保存在哪里了
            'files': results[:200],
            'download_url': None # 不再需要下载 ZIP
        })

    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/info')
def info():
    return jsonify({'name': 'vivo Backup Decryptor (本地版)', 'version': '2.2'})

def open_browser():
    webbrowser.open_new('http://127.0.0.1:5000/')

if __name__ == '__main__':
    Timer(1.5, open_browser).start()
    app.run(host='127.0.0.1', port=5000)