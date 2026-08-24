"""
Web interface for vivo Backup Decryptor
Provides a user-friendly browser-based GUI for decryption.
Supports BOTH backup formats (auto-detected):
  - PhoneClone (互传, XOR)        -> decrypt.py
  - vivo Suite (办公套件, AES-GCM) -> decrypt_suite.py
"""

from flask import Flask, render_template, request, jsonify, send_file
import os
import json
import tempfile
import shutil
import zipfile
import traceback
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import decrypt
import decrypt_suite

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024 * 1024  # 2GB max upload
app.config['UPLOAD_FOLDER'] = tempfile.gettempdir()


def detect_format(backup_dir):
    """Detect backup format from directory structure."""
    has_db = os.path.isdir(os.path.join(backup_dir, 'db'))
    has_metadata = os.path.isfile(os.path.join(backup_dir, 'metadata'))
    has_common = os.path.isdir(os.path.join(backup_dir, 'common'))
    if has_db:
        return 'phoneclone'
    if has_metadata or has_common:
        return 'suite'
    return None


def _zip_dir(output_dir, zip_path):
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, _dirs, files in os.walk(output_dir):
            for file in files:
                file_path = os.path.join(root, file)
                arcname = os.path.relpath(file_path, output_dir)
                zipf.write(file_path, arcname)


def _decrypt_phoneclone(backup_dir, output_dir):
    """Old PhoneClone (XOR) decryption."""
    hash_to_path = decrypt.parse_file_index(os.path.join(backup_dir, 'db'))
    results = []
    success = failed = 0
    for filename in os.listdir(backup_dir):
        filepath = os.path.join(backup_dir, filename)
        if not os.path.isfile(filepath):
            continue
        if len(filename) != 40 or not all(c in '0123456789abcdef' for c in filename):
            continue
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
        results.append({'hash': filename,
                        'original_name': original_path or (filename + ext),
                        'status': 'success', 'size': len(decrypted), 'type': ext})
    return results, {'success': success, 'failed': failed,
                     'total': success + failed, 'index_entries': len(hash_to_path)}


def _decrypt_suite(backup_dir, output_dir, password):
    """New vivo Suite (AES-GCM) decryption."""
    if not password:
        raise ValueError('办公套件备份需要密码（创建备份时设置的密码）')
    metadata = decrypt_suite.load_metadata(backup_dir)
    K = decrypt_suite.derive_keys(password, metadata)
    results = []
    success = 0
    for c in decrypt_suite.list_containers(backup_dir):
        sub = os.path.join(output_dir, c)
        os.makedirs(sub, exist_ok=True)
        n, w, nrec, kind = decrypt_suite.decrypt_container(backup_dir, c, K, output_dir)
        success += n
        results.append({'container': c, 'kind': kind,
                        'records': nrec, 'files': n, 'size': w})
    stats = {'success': success, 'failed': 0, 'total': success,
             'containers': len(results)}
    return results, stats


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/decrypt', methods=['POST'])
def decrypt_backup():
    if 'files' not in request.files:
        return jsonify({'error': 'No files uploaded'}), 400
    files = request.files.getlist('files')
    if not files:
        return jsonify({'error': 'Empty file list'}), 400

    fmt = request.form.get('format', 'auto')
    password = request.form.get('password', '')

    temp_dir = tempfile.mkdtemp(prefix='vivo_backup_')
    backup_dir = os.path.join(temp_dir, 'backup')
    output_dir = os.path.join(temp_dir, 'decrypted')
    os.makedirs(backup_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)

    try:
        # Save uploaded files (reconstruct directory structure)
        for file in files:
            if file.filename:
                filepath = os.path.join(backup_dir, file.filename.replace('\\', '/'))
                os.makedirs(os.path.dirname(filepath), exist_ok=True)
                file.save(filepath)

        # Detect / force format
        detected = detect_format(backup_dir)
        use_fmt = fmt if fmt != 'auto' else (detected or '')
        if not use_fmt:
            raise ValueError('无法识别备份格式：缺少 db/（互传）或 metadata/common（办公套件）')

        if use_fmt == 'phoneclone':
            results, stats = _decrypt_phoneclone(backup_dir, output_dir)
            meta = decrypt.parse_backup_metadata(backup_dir)
        else:
            results, stats = _decrypt_suite(backup_dir, output_dir, password)
            meta = decrypt_suite.load_metadata(backup_dir)

        zip_path = os.path.join(temp_dir, 'decrypted_backup.zip')
        _zip_dir(output_dir, zip_path)

        return jsonify({
            'success': True,
            'format': use_fmt,
            'metadata': meta,
            'stats': stats,
            'files': results[:200],
            'download_url': f'/api/download/{os.path.basename(temp_dir)}'
        })

    except Exception as e:
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir, ignore_errors=True)
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


@app.route('/api/download/<session_id>')
def download_result(session_id):
    temp_dir = os.path.join(tempfile.gettempdir(), session_id)
    zip_path = os.path.join(temp_dir, 'decrypted_backup.zip')
    if not os.path.exists(zip_path):
        return jsonify({'error': 'File not found or expired'}), 404
    response = send_file(zip_path, as_attachment=True,
                         download_name='vivo_backup_decrypted.zip',
                         mimetype='application/zip')
    # best-effort cleanup after streaming
    try:
        shutil.rmtree(temp_dir, ignore_errors=True)
    except Exception:
        pass
    return response


@app.route('/api/info')
def info():
    return jsonify({
        'name': 'vivo Backup Decryptor',
        'version': '1.1.0',
        'formats': [
            {'id': 'phoneclone', 'name': '互传 (PhoneClone)',
             'encryption': 'XOR fixed 8-byte key', 'needs_password': False,
             'supported': ['JPEG', 'WebP', 'PNG', 'MP4', 'ZIP', 'PDF', 'MP3']},
            {'id': 'suite', 'name': '办公套件 (vivo Suite)',
             'encryption': 'AES-256-GCM (password-derived)', 'needs_password': True,
             'supported': ['Media', 'Documents', 'App data', 'Tar(.ab)', 'Stream ZIP']},
        ],
    })


if __name__ == '__main__':
    print('='*50)
    print('vivo Backup Decryptor - Web Interface')
    print('支持格式: 互传(PhoneClone) + 办公套件(vivo Suite)')
    print('='*50)
    print('Starting server at http://localhost:5000')
    print('Press Ctrl+C to stop')
    print('='*50)
    app.run(debug=True, host='0.0.0.0', port=5000)
