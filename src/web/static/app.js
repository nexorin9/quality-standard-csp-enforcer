// 医嘱验证表单 JavaScript

// WebSocket全局变量
let socket = null;
let isWebSocketMode = false;

document.addEventListener('DOMContentLoaded', function() {
    const form = document.getElementById('verifyForm');
    const loading = document.getElementById('loading');
    const resultSection = document.getElementById('resultSection');
    const errorAlert = document.getElementById('errorAlert');
    const successAlert = document.getElementById('successAlert');
    const wsStatus = document.getElementById('wsStatus');
    const wsStatusText = document.getElementById('wsStatusText');
    const submitBtn = document.getElementById('submitBtn');
    const submitBtnText = document.getElementById('submitBtnText');

    // 疾病选择变化时更新表单提示
    const diseaseSelect = document.getElementById('diseaseCode');
    if (diseaseSelect) {
        diseaseSelect.addEventListener('change', function() {
            const selectedOption = this.options[this.selectedIndex];
            if (selectedOption.dataset.desc) {
                console.log('Selected disease:', selectedOption.dataset.desc);
            }
            // 清除验证状态
            this.classList.remove('is-invalid');
        });
    }

    // 表单字段输入时清除验证状态
    const patientIdInput = document.getElementById('patientId');
    if (patientIdInput) {
        patientIdInput.addEventListener('input', function() {
            this.classList.remove('is-invalid');
        });
    }

    const drugNameInput = document.getElementById('drugName');
    if (drugNameInput) {
        drugNameInput.addEventListener('input', function() {
            this.classList.remove('is-invalid');
        });
    }

    const dosageInput = document.getElementById('dosage');
    if (dosageInput) {
        dosageInput.addEventListener('input', function() {
            this.classList.remove('is-invalid');
        });
    }

    // 模式切换
    const modeRadios = document.querySelectorAll('input[name="verifyMode"]');
    modeRadios.forEach(function(radio) {
        radio.addEventListener('change', function() {
            isWebSocketMode = this.value === 'websocket';
            if (isWebSocketMode) {
                initWebSocket();
                wsStatus.style.display = 'block';
                if (socket && socket.connected) {
                    wsStatusText.textContent = 'WebSocket已连接，可以发送实时验证请求';
                    wsStatus.className = 'alert alert-success';
                } else {
                    wsStatusText.textContent = '正在连接WebSocket...';
                    wsStatus.className = 'alert alert-info';
                }
            } else {
                wsStatus.style.display = 'none';
                if (socket) {
                    socket.disconnect();
                    socket = null;
                }
            }
        });
    });

    // 初始化WebSocket连接
    function initWebSocket() {
        if (socket && socket.connected) {
            return;
        }

        // 使用socket.io客户端
        socket = io();

        socket.on('connect', function() {
            console.log('WebSocket connected');
            wsStatusText.textContent = 'WebSocket已连接，可以发送实时验证请求';
            wsStatus.className = 'alert alert-success';
        });

        socket.on('disconnect', function() {
            console.log('WebSocket disconnected');
            wsStatusText.textContent = 'WebSocket连接已断开';
            wsStatus.className = 'alert alert-error';
        });

        socket.on('connected', function(data) {
            console.log('Server acknowledged:', data);
        });

        socket.on('verify_result', function(result) {
            console.log('Received verify result:', result);
            loading.classList.remove('show');
            setButtonLoading(false);

            if (result.success) {
                if (result.total_violations > 0) {
                    displayViolations(result);
                    successAlert.querySelector('span').textContent = '检测到 ' + result.total_violations + ' 条违规';
                    successAlert.classList.add('show');
                } else {
                    successAlert.querySelector('span').textContent = '医嘱验证通过，无违规';
                    successAlert.classList.add('show');
                }
                resultSection.classList.add('show');
                // 滚动到结果区域
                resultSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
            } else {
                errorAlert.querySelector('span').textContent = result.message || '验证失败';
                errorAlert.classList.add('show');
            }
        });

        socket.on('error', function(err) {
            console.error('WebSocket error:', err);
            loading.classList.remove('show');
            errorAlert.querySelector('span').textContent = 'WebSocket错误: ' + err;
            errorAlert.classList.add('show');
        });
    }

    // 收集表单数据
    function collectFormData() {
        const formData = {
            patient_id: document.getElementById('patientId').value,
            diagnosis_code: document.getElementById('diseaseCode').value,
            diagnosis_name: document.getElementById('diseaseCode').options[document.getElementById('diseaseCode').selectedIndex].text,
            orders: [{
                order_id: 'ORD' + Date.now(),
                drug_code: '',
                drug_name: document.getElementById('drugName').value,
                dosage: parseFloat(document.getElementById('dosage').value) || 0,
                dosage_unit: document.getElementById('dosageUnit').value,
                route: document.getElementById('route').value
            }],
            patient_state: {}
        };

        // 添加检验值（如果有）
        const egfrInput = document.getElementById('egfr');
        if (egfrInput && egfrInput.value) {
            formData.patient_state.eGFR = parseFloat(egfrInput.value);
        }

        const potassiumInput = document.getElementById('potassium');
        if (potassiumInput && potassiumInput.value) {
            formData.patient_state.serum_potassium = parseFloat(potassiumInput.value);
        }

        return formData;
    }

    // 表单验证
    function validateForm() {
        let isValid = true;
        const patientId = document.getElementById('patientId');
        const diseaseCode = document.getElementById('diseaseCode');
        const drugName = document.getElementById('drugName');
        const dosage = document.getElementById('dosage');

        // 验证患者ID
        if (!patientId.value.trim()) {
            patientId.classList.add('is-invalid');
            isValid = false;
        }

        // 验证病种选择
        if (!diseaseCode.value) {
            diseaseCode.classList.add('is-invalid');
            isValid = false;
        }

        // 验证药品名称
        if (!drugName.value.trim()) {
            drugName.classList.add('is-invalid');
            isValid = false;
        }

        // 验证剂量
        if (!dosage.value || parseFloat(dosage.value) <= 0) {
            dosage.classList.add('is-invalid');
            isValid = false;
        }

        return isValid;
    }

    // 设置按钮loading状态
    function setButtonLoading(isLoading) {
        if (isLoading) {
            submitBtn.disabled = true;
            submitBtnText.innerHTML = '<span class="spinner-small"></span>验证中...';
        } else {
            submitBtn.disabled = false;
            submitBtnText.innerHTML = '🔍 验证医嘱';
        }
    }

    // 表单提交
    if (form) {
        form.addEventListener('submit', async function(e) {
            e.preventDefault();

            // 隐藏之前的结果
            resultSection.classList.remove('show');
            errorAlert.classList.remove('show');
            successAlert.classList.remove('show');

            // 表单验证
            if (!validateForm()) {
                return;
            }

            // 显示loading
            loading.classList.add('show');
            setButtonLoading(true);

            const formData = collectFormData();

            if (isWebSocketMode && socket && socket.connected) {
                // WebSocket模式
                socket.emit('verify_order', formData);
            } else {
                // HTTP API模式
                try {
                    const response = await fetch('/api/verify-order', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify(formData)
                    });

                    const result = await response.json();

                    loading.classList.remove('show');
                    setButtonLoading(false);

                    if (result.success) {
                        if (result.total_violations > 0) {
                            displayViolations(result);
                            successAlert.querySelector('span').textContent = '检测到 ' + result.total_violations + ' 条违规';
                            successAlert.classList.add('show');
                        } else {
                            successAlert.querySelector('span').textContent = '医嘱验证通过，无违规';
                            successAlert.classList.add('show');
                        }
                        resultSection.classList.add('show');
                        // 滚动到结果区域
                        resultSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
                    } else {
                        errorAlert.querySelector('span').textContent = result.message || '验证失败';
                        errorAlert.classList.add('show');
                    }
                } catch (error) {
                    loading.classList.remove('show');
                    setButtonLoading(false);
                    errorAlert.querySelector('span').textContent = '请求失败: ' + error.message;
                    errorAlert.classList.add('show');
                }
            }
        });
    }

    // 显示违规结果
    function displayViolations(result) {
        const tbody = document.getElementById('violationsBody');
        tbody.innerHTML = '';

        result.violations.forEach(function(v) {
            const tr = document.createElement('tr');

            const severityClass = 'severity-' + (v.severity || 'warning');
            const severityBadge = '<span class="severity-badge ' + (v.severity || 'warning') + '">' +
                (v.severity === 'critical' ? '严重' : v.severity === 'major' ? '主要' : '警告') + '</span>';

            tr.innerHTML = `
                <td>${v.constraint_id || ''}</td>
                <td>${v.constraint_type || ''}</td>
                <td>${severityBadge}</td>
                <td>${v.description || ''}</td>
                <td>${(v.violated_items || []).join(', ')}</td>
                <td>${(v.recommendations || []).join(', ')}</td>
            `;

            tbody.appendChild(tr);
        });

        // 更新汇总
        const summary = result.summary || {};
        document.getElementById('totalViolations').textContent = result.total_violations || 0;
        document.getElementById('criticalCount').textContent = summary.critical || 0;
        document.getElementById('majorCount').textContent = summary.major || 0;
        document.getElementById('warningCount').textContent = summary.warning || 0;
    }
});

// 添加订单（用于动态添加多药品）
function addOrder() {
    const ordersContainer = document.getElementById('ordersContainer');
    const orderDiv = document.createElement('div');
    orderDiv.className = 'order-item card';
    orderDiv.innerHTML = `
        <div class="form-group">
            <label class="form-label">药品名称</label>
            <input type="text" class="form-control drug-name" placeholder="输入药品名称">
        </div>
        <div class="form-group">
            <label class="form-label">剂量</label>
            <input type="number" class="form-control dosage" placeholder="剂量数值">
        </div>
        <div class="form-group">
            <label class="form-label">单位</label>
            <select class="form-control dosage-unit">
                <option value="mg">mg</option>
                <option value="g">g</option>
                <option value="ml">ml</option>
                <option value="片">片</option>
                <option value="支">支</option>
            </select>
        </div>
        <div class="form-group">
            <label class="form-label">给药途径</label>
            <select class="form-control route">
                <option value="口服">口服</option>
                <option value="静脉注射">静脉注射</option>
                <option value="静脉滴注">静脉滴注</option>
                <option value="皮下注射">皮下注射</option>
                <option value="肌内注射">肌内注射</option>
                <option value="外用">外用</option>
            </select>
        </div>
    `;
    ordersContainer.appendChild(orderDiv);
}