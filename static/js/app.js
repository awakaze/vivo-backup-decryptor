// vivo Backup Decryptor - Web Interface JavaScript (本地极速版)

// DOM Elements
const backupPathInput = document.getElementById('backupPath');
const btnSelectFolder = document.getElementById('btnSelectFolder');
const decryptBtn = document.getElementById('decryptBtn');
const passwordInput = document.getElementById('passwordInput'); // 如果你的 HTML 没这个 ID 请确保它存在
const formatSelect = document.getElementById('formatSelect');   // 如果你的 HTML 没这个 ID 请确保它存在
const salvageCheck = document.getElementById('salvageCheck');

const uploadSection = document.getElementById('uploadSection');
const progressSection = document.getElementById('progressSection');
const resultsSection = document.getElementById('resultsSection');

const progressFill = document.getElementById('progressFill');
const progressText = document.getElementById('progressText');

const statSuccess = document.getElementById('statSuccess');
const statFailed = document.getElementById('statFailed');
const statTotal = document.getElementById('statTotal');
const backupInfo = document.getElementById('backupInfo');
const fileList = document.getElementById('fileList');

const resetBtn = document.getElementById('resetBtn');
const downloadBtn = document.getElementById('downloadBtn');

// 1. 唤起系统文件夹选择器
btnSelectFolder.addEventListener('click', async () => {
    try {
        const response = await fetch('/api/select_folder');
        const data = await response.json();
        if (data.path) {
            backupPathInput.value = data.path;
        }
    } catch (err) {
        console.error('无法唤起选择窗口:', err);
        alert('无法唤起文件夹选择窗口，请检查后端运行状态。');
    }
});

// 2. 绑定解密和重置按钮
decryptBtn.addEventListener('click', startDecryption);
resetBtn.addEventListener('click', reset);

// 如果原本有下载按钮，现在隐藏它（因为文件已经直接保存在本地了）
if (downloadBtn) {
    downloadBtn.style.display = 'none'; 
}

// 3. 开始解密流程
async function startDecryption() {
    const backupPath = backupPathInput.value.trim();

    if (!backupPath) {
        alert('请先选择或输入 vivo 备份文件夹的路径！');
        return;
    }

    // 切换界面状态
    uploadSection.style.display = 'none';
    progressSection.style.display = 'block';

    // 准备发送给后端的数据（只需发送路径和密码）
    const formData = new FormData();
    formData.append('path', backupPath);
    formData.append('format', formatSelect ? formatSelect.value : 'auto');
    formData.append('password', passwordInput ? passwordInput.value : '');
    formData.append('salvage', salvageCheck && salvageCheck.checked ? '1' : '0');

    try {
        updateProgress(50, '正在本地极速解密中，请稍候...');

        // 发送请求
        const response = await fetch('/api/decrypt', {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            // 后端已经把失败原因放在 error 字段，别再吞掉只显示状态码
            let message = `服务器错误: ${response.status}`;
            try {
                const body = await response.json();
                if (body && body.error) message = body.error;
            } catch (_) { /* 响应不是 JSON 时保留状态码 */ }
            throw new Error(message);
        }

        const result = await response.json();

        if (result.error) {
            throw new Error(result.error);
        }

        updateProgress(100, '解密完成！');

        // 延迟展示结果
        setTimeout(() => {
            showResults(result);
            // 弹出重要提示，告知用户文件保存在哪里
            alert(`解密成功！\n文件已直接保存在原备份目录下的 "_已解密" 文件夹中：\n\n${result.output_dir}`);
        }, 500);

    } catch (error) {
        console.error('解密错误:', error);
        alert(`解密失败: ${error.message}`);
        reset();
    }
}

// 4. 更新进度条
function updateProgress(percent, text) {
    progressFill.style.width = `${percent}%`;
    progressText.textContent = text;
}

// 5. 展示解密结果
function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
}

function showResults(result) {
    progressSection.style.display = 'none';
    resultsSection.style.display = 'block';

    // 更新数据统计
    statSuccess.textContent = result.stats.success;
    statFailed.textContent = result.stats.failed;
    statTotal.textContent = result.stats.total;

    // 显示格式信息
    const fmtName = result.format === 'suite' ? '办公套件 (vivo Suite, AES-GCM)'
                    : result.format === 'phoneclone' ? '互传 (PhoneClone, XOR)' : 'Unknown';
    backupInfo.innerHTML = `<p><strong>格式:</strong> ${fmtName}</p>`;
    backupInfo.innerHTML += `<p><strong>保存位置:</strong> ${result.output_dir}</p>`;

    // 显示元数据信息
    if (result.metadata) {
        const meta = result.metadata;
        if (meta.model) backupInfo.innerHTML += `<p><strong>设备型号:</strong> ${meta.model}</p>`;
        if (meta.backupPackageVer) backupInfo.innerHTML += `<p><strong>备份版本:</strong> ${meta.backupPackageVer}</p>`;
        if (meta.success !== undefined) backupInfo.innerHTML += `<p><strong>状态:</strong> ${meta.success ? '✅ 完整' : '⚠️ 不完整'}</p>`;
        if (meta.d7) backupInfo.innerHTML += `<p><strong>设备型号(Suite):</strong> ${meta.d7}</p>`;
        if (result.stats.index_entries !== undefined) backupInfo.innerHTML += `<p><strong>索引条目:</strong> ${result.stats.index_entries}</p>`;
        if (result.stats.containers !== undefined) backupInfo.innerHTML += `<p><strong>容器数量:</strong> ${result.stats.containers}</p>`;
        if (result.stats.files !== undefined) backupInfo.innerHTML += `<p><strong>文件数:</strong> ${result.stats.files}</p>`;
    }

    // 显示提示：回退命名 / 降级存放 / 容器失败
    const warnings = (result.stats && result.stats.warnings) || [];
    if (warnings.length > 0) {
        backupInfo.innerHTML += `<p><strong>提示:</strong> ${warnings.length} 条（部分文件使用了回退命名或未成功写入）</p>`;
        backupInfo.innerHTML += warnings.slice(0, 5).map(w =>
            `<p style="color:#b45309; font-size:0.9em;">⚠️ ${escapeHtml(w)}</p>`).join('');
        if (warnings.length > 5) {
            backupInfo.innerHTML += `<p style="color:#b45309; font-size:0.9em;">… 其余 ${warnings.length - 5} 条见服务端窗口输出</p>`;
        }
    }

    // 显示文件列表片段
    if (result.files && result.files.length > 0) {
        const isSuite = result.format === 'suite';
        const fileItems = result.files
            .filter(f => f.status === 'success' || f.files !== undefined)
            .slice(0, 50)
            .map(f => {
                if (isSuite) {
                    return `
                        <div class="file-item" style="display:flex; justify-content:space-between; border-bottom:1px solid #eee; padding:5px 0;">
                            <span class="file-name" style="word-break: break-all;">${f.container}</span>
                            <span class="file-type" style="color: #666; font-size: 0.9em;">${f.files} 文件 / ${(f.size/1048576).toFixed(1)} MB</span>
                        </div>
                    `;
                }
                const name = (f.original_name || '').split(/[\\/]/).pop();
                return `
                    <div class="file-item" style="display:flex; justify-content:space-between; border-bottom:1px solid #eee; padding:5px 0;">
                        <span class="file-name" style="word-break: break-all;">${name}</span>
                        <span class="file-type" style="color: #666; font-size: 0.9em;">${f.type || '未知类型'}</span>
                    </div>
                `;
            })
            .join('');

        fileList.innerHTML = fileItems;

        if (result.files.length > 50) {
            fileList.innerHTML += `
                <div class="file-item" style="text-align:center; padding:10px 0; color:#888;">
                    <span>... 以及其他 ${result.files.length - 50} 个项目（已全部保存在本地）</span>
                </div>
            `;
        }
    } else {
        fileList.innerHTML = `<div style="text-align:center; padding:20px; color:#999;">无详细文件列表</div>`;
    }
}

// 6. 重置界面状态
function reset() {
    backupPathInput.value = '';
    
    uploadSection.style.display = 'block';
    progressSection.style.display = 'none';
    resultsSection.style.display = 'none';

    progressFill.style.width = '0%';
    progressText.textContent = '准备就绪...';
}

// 页面加载完毕后获取后端信息
window.addEventListener('DOMContentLoaded', async () => {
    try {
        const response = await fetch('/api/info');
        const info = await response.json();
        console.log('vivo Backup Decryptor (本地极速版) loaded:', info);
    } catch (error) {
        console.error('Failed to load tool info:', error);
    }
});