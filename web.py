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
            
        original_path = hash_to_path.get(filename)
        if original_path:
            original_name = os.path.basename(original_path)
            rel_dir = os.path.dirname(original_path)
            if rel_dir.startswith('storage/emulated/0/'):
                rel_dir = rel_dir[len('storage/emulated/0/'):]
            out_subdir = os.path.join(output_dir, rel_dir)
            os.makedirs(out_subdir, exist_ok=True)
            out_path = os.path.join(out_subdir, original_name)
        else:
            out_path = os.path.join(output_dir, filename + ext)
            
        with open(out_path, 'wb') as f:
            f.write(decrypted)
        success += 1
        results.append({'hash': filename, 'status': 'success', 'size': len(decrypted), 'type': ext})
    return results, {'success': success, 'failed': failed, 'total': success + failed, 'index_entries': len(hash_to_path)}

def _decrypt_suite(backup_dir, output_dir, password):
    if not password:
        raise ValueError('办公套件备份需要密码')
    metadata = decrypt_suite.load_metadata(backup_dir)
    K = decrypt_suite.derive_keys(password, metadata)
    results = []
    success = 0
    for c in decrypt_suite.list_containers(backup_dir):
        sub = os.path.join(output_dir, c)
        os.makedirs(sub, exist_ok=True)
        n, w, nrec, kind = decrypt_suite.decrypt_container(backup_dir, c, K, output_dir)
        success += n
        results.append({'container': c, 'kind': kind, 'records': nrec, 'files': n, 'size': w})
    return results, {'success': success, 'failed': 0, 'total': success, 'containers': len(results)}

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
            results, stats = _decrypt_suite(backup_dir, output_dir, password)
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
    return jsonify({'name': 'vivo Backup Decryptor (本地版)', 'version': '2.0'})

def open_browser():
    webbrowser.open_new('http://127.0.0.1:5000/')

if __name__ == '__main__':
    Timer(1.5, open_browser).start()
    app.run(host='127.0.0.1', port=5000)