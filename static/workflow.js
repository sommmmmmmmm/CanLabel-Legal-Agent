// DOM 요소
const loadExampleBtn = document.getElementById('loadExampleBtn');
const processBtn = document.getElementById('processBtn');
const resetBtn = document.getElementById('resetBtn');

const productNameInput = document.getElementById('productName');
const volumeInput = document.getElementById('volume');
const ingredientsInput = document.getElementById('ingredients');
const nutritionInfoInput = document.getElementById('nutritionInfo');

const workflowSection = document.getElementById('workflowSection');
const resultSection = document.getElementById('resultSection');
const progressText = document.getElementById('progressText');
const totalDuration = document.getElementById('totalDuration');

// 초기화
document.addEventListener('DOMContentLoaded', () => {
    setupEventListeners();
});

function setupEventListeners() {
    loadExampleBtn.addEventListener('click', loadExample);
    processBtn.addEventListener('click', startProcess);
    resetBtn.addEventListener('click', reset);
}

// 예제 데이터 로드
async function loadExample() {
    try {
        const response = await fetch('/api/workflow/example');
        const data = await response.json();
        
        productNameInput.value = data.product_name;
        volumeInput.value = data.volume;
        ingredientsInput.value = data.ingredients.join(', ');
        nutritionInfoInput.value = JSON.stringify(data.nutrition_info, null, 2);
        
        showNotification('예제 데이터를 불러왔습니다!', 'success');
    } catch (error) {
        showNotification('예제 데이터 로드 실패: ' + error.message, 'error');
    }
}

// 처리 시작
async function startProcess() {
    // 입력 검증
    const labelData = collectInputData();
    if (!labelData) {
        showNotification('모든 필드를 올바르게 입력해주세요.', 'error');
        return;
    }
    
    // UI 초기화
    workflowSection.style.display = 'block';
    resultSection.style.display = 'none';
    processBtn.disabled = true;
    resetWorkflowSteps();
    
    // 스크롤
    workflowSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    
    try {
        // API 호출
        const response = await fetch('/api/workflow/process', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(labelData)
        });
        
        const result = await response.json();
        
        if (result.success) {
            // 각 단계를 순차적으로 표시
            await displayWorkflowSteps(result.steps);
            
            // 최종 결과 표시 (validation 및 diff_result 포함)
            displayFinalResult(
                result.final_label, 
                result.total_duration_ms,
                result.validation,
                result.diff_result
            );
        } else {
            showNotification('처리 실패: ' + result.error, 'error');
            if (result.steps) {
                await displayWorkflowSteps(result.steps);
            }
        }
    } catch (error) {
        showNotification('서버 오류: ' + error.message, 'error');
    } finally {
        processBtn.disabled = false;
    }
}

// 입력 데이터 수집
function collectInputData() {
    try {
        const productName = productNameInput.value.trim();
        const volume = volumeInput.value.trim();
        const ingredients = ingredientsInput.value.split(',').map(s => s.trim()).filter(s => s);
        const nutritionInfo = JSON.parse(nutritionInfoInput.value);
        
        if (!productName || !volume || ingredients.length === 0 || !nutritionInfo) {
            return null;
        }
        
        return {
            product_name: productName,
            volume: volume,
            ingredients: ingredients,
            nutrition_info: nutritionInfo
        };
    } catch (error) {
        console.error('입력 데이터 파싱 오류:', error);
        return null;
    }
}

// 워크플로우 단계 초기화
function resetWorkflowSteps() {
    const steps = document.querySelectorAll('.workflow-step');
    steps.forEach(step => {
        step.classList.remove('processing', 'completed', 'error');
        const status = step.querySelector('.step-status');
        status.className = 'step-status pending';
        status.textContent = '대기중';
        
        const result = step.querySelector('.step-result');
        result.style.display = 'none';
        result.innerHTML = '';
    });
    
    progressText.textContent = '준비 중...';
    totalDuration.textContent = '0ms';
}

// 워크플로우 단계 표시 (순차적 애니메이션)
async function displayWorkflowSteps(steps) {
    for (let i = 0; i < steps.length; i++) {
        const stepData = steps[i];
        await displayStep(stepData);
        await sleep(200); // 단계 간 딜레이
    }
    
    // 전체 완료
    const totalMs = steps.reduce((sum, s) => sum + (s.duration_ms || 0), 0);
    totalDuration.textContent = `${totalMs}ms`;
    progressText.textContent = '완료!';
}

// 개별 단계 표시
async function displayStep(stepData) {
    const stepElement = document.querySelector(`.workflow-step[data-step="${stepData.step}"]`);
    if (!stepElement) return;
    
    // 처리 중 상태
    stepElement.classList.add('processing');
    const status = stepElement.querySelector('.step-status');
    status.className = 'step-status processing';
    status.textContent = '처리중';
    
    // 진행 상황 텍스트 업데이트
    progressText.innerHTML = `<span class="loading-dots">단계 ${stepData.step}: ${stepData.name} 처리 중</span>`;
    
    // 처리 시뮬레이션 (실제 처리 시간의 최소값)
    await sleep(Math.max(100, stepData.duration_ms || 0));
    
    // 완료 또는 오류 상태
    stepElement.classList.remove('processing');
    
    if (stepData.status === 'completed') {
        stepElement.classList.add('completed');
        status.className = 'step-status completed';
        status.textContent = `완료 (${stepData.duration_ms}ms)`;
        
        // 결과 표시
        if (stepData.result) {
            displayStepResult(stepElement, stepData.result, stepData.step);
        }
    } else if (stepData.status === 'error') {
        stepElement.classList.add('error');
        status.className = 'step-status error';
        status.textContent = '오류';
        
        // 오류 메시지 표시
        const resultDiv = stepElement.querySelector('.step-result');
        resultDiv.innerHTML = `<div style="color: var(--error-color); font-weight: 600;">❌ ${stepData.error}</div>`;
        resultDiv.style.display = 'block';
    }
}

// 단계별 결과 표시
function displayStepResult(stepElement, result, stepNumber) {
    const resultDiv = stepElement.querySelector('.step-result');
    let html = '';
    
    switch (stepNumber) {
        case 1: // 한글 → 영어 매핑
            html = `
                <h4>매핑 결과</h4>
                <ul>
                    <li>총 매핑 수: <span class="result-badge primary">${result.total_mappings}개</span></li>
                    ${result.mapped_nutrients && result.mapped_nutrients.length > 0 ? 
                        `<li>영양소: ${result.mapped_nutrients.join(', ')} 외</li>` : ''}
                    ${result.mapped_ingredients && result.mapped_ingredients.length > 0 ? 
                        `<li>성분: ${result.mapped_ingredients.join(', ')} 외</li>` : ''}
                </ul>
            `;
            break;
            
        case 2: // 치명적 오류 체크
            html = `
                <h4>검증 결과</h4>
                <ul>
                    <li>${result.status}</li>
                </ul>
            `;
            break;
            
        case 3: // 병렬 처리
            html = `
                <h4>병렬 처리 결과</h4>
                <ul>
                    <li>오타 경고: <span class="result-badge ${result.spell_warnings > 0 ? 'warning' : 'success'}">
                        ${result.spell_warnings}건
                    </span></li>
                    <li>단위 변환: <span class="result-badge success">${result.conversions}건</span></li>
                </ul>
                ${result.spell_warnings_detail && result.spell_warnings_detail.length > 0 ? 
                    `<div style="margin-top: 10px; font-size: 0.85rem; color: var(--text-secondary);">
                        ${result.spell_warnings_detail.slice(0, 2).join(', ')}
                    </div>` : ''}
            `;
            break;
            
        case 4: // 결과 병합
            html = `
                <h4>병합 완료</h4>
                <ul>
                    <li>${result.status}</li>
                </ul>
            `;
            break;
            
        case 5: // RAG 검증
            html = `
                <h4>RAG 검색 결과</h4>
                <ul>
                    <li>검색 문서: <span class="result-badge primary">${result.documents_searched}개</span></li>
                    <li>관련 문서: <span class="result-badge success">${result.relevant_documents}개</span></li>
                    <li>카테고리: ${result.categories.join(', ')}</li>
                    <li>주제: ${result.topics.join(', ')}</li>
                </ul>
            `;
            break;
            
        case 6: // LLM 수정 제안
            html = `
                <h4>수정 제안</h4>
                <ul>
                    ${result.suggestions.map(s => `<li>${s}</li>`).join('')}
                    <li>참조 규정: ${result.regulation_citations.join(', ')}</li>
                </ul>
            `;
            break;
            
        case 7: // 최종 출력
            html = `
                <h4>FDA 라벨 생성 완료</h4>
                <ul>
                    <li>제품명: ${result.product_name}</li>
                    <li>제공량: ${result.serving_size}</li>
                    <li>영양소: ${Object.keys(result.nutrients || {}).length}개</li>
                </ul>
            `;
            break;
    }
    
    resultDiv.innerHTML = html;
    resultDiv.style.display = 'block';
}

// 최종 결과 표시 (맞춤법 검사 스타일)
function displayFinalResult(fdaLabel, totalMs, validation, diffResult) {
    resultSection.style.display = 'block';
    
    // 좌측: 원본 문서 (하이라이트와 함께)
    if (validation && validation.original_json) {
        displayOriginalDocument(validation.original_json, validation.highlights || []);
    }
    
    // 우측: 오류 카드 목록
    if (validation && validation.highlights) {
        displayErrorCards(validation.highlights);
    }
    
    // FDA 라벨 표시 (하단)
    const fdaLabelDiv = document.getElementById('fdaLabel');
    fdaLabelDiv.innerHTML = generateFDALabel(fdaLabel);
    
    // 통계 표시
    const statsDiv = document.getElementById('processingStats');
    statsDiv.innerHTML = `
        <div class="stat-item">
            <span class="stat-label">전체 처리 시간</span>
            <span class="stat-value">${totalMs}ms</span>
        </div>
        <div class="stat-item">
            <span class="stat-label">수정 제안</span>
            <span class="stat-value">${(validation.highlights || []).length}건</span>
        </div>
        <div class="stat-item">
            <span class="stat-label">영양소 항목</span>
            <span class="stat-value">${Object.keys(fdaLabel.nutrients || {}).length}개</span>
        </div>
        <div class="stat-item">
            <span class="stat-label">원재료</span>
            <span class="stat-value">${fdaLabel.ingredients.length}개</span>
        </div>
    `;
    
    // 스크롤
    setTimeout(() => {
        resultSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 500);
}

// 좌측: 원본 문서 표시 (하이라이트 포함)
function displayOriginalDocument(original, highlights) {
    const originalDoc = document.getElementById('originalDocument');
    
    // 하이라이트 맵 생성
    const highlightMap = new Map();
    highlights.forEach(h => {
        highlightMap.set(h.path, h);
    });
    
    // JSON을 보기 좋게 렌더링
    originalDoc.innerHTML = renderJSONWithInlineHighlights(original, highlightMap);
}

// JSON을 하이라이트와 함께 렌더링 (맞춤법 검사 스타일)
function renderJSONWithInlineHighlights(obj, highlightMap, path = '', indent = 0) {
    const indentStr = '  '.repeat(indent);
    let html = '';
    
    if (typeof obj === 'object' && obj !== null) {
        if (Array.isArray(obj)) {
            html += `${indentStr}[\n`;
            obj.forEach((item, index) => {
                const currentPath = `${path}[${index}]`;
                html += renderJSONWithInlineHighlights(item, highlightMap, currentPath, indent + 1);
                if (index < obj.length - 1) html += ',';
                html += '\n';
            });
            html += `${indentStr}]`;
        } else {
            html += `${indentStr}{\n`;
            const keys = Object.keys(obj);
            keys.forEach((key, index) => {
                const currentPath = path ? `${path}.${key}` : key;
                const highlight = highlightMap.get(currentPath);
                
                html += `${indentStr}  <span class="json-key">"${key}"</span>: `;
                
                const val = obj[key];
                if (typeof val === 'object' && val !== null) {
                    html += '\n' + renderJSONWithInlineHighlights(val, highlightMap, currentPath, indent + 1);
                } else {
                    const valueStr = JSON.stringify(val);
                    if (highlight) {
                        const highlightClass = `highlight ${highlight.error_type}`;
                        html += `<span class="${highlightClass}" data-highlight-index="${Array.from(highlightMap.values()).indexOf(highlight)}" title="${highlight.message || ''}">${valueStr}</span>`;
                    } else {
                        html += `<span class="json-value">${valueStr}</span>`;
                    }
                }
                
                if (index < keys.length - 1) html += ',';
                html += '\n';
            });
            html += `${indentStr}}`;
        }
    } else {
        const valueStr = JSON.stringify(obj);
        html += `${indentStr}<span class="json-value">${valueStr}</span>`;
    }
    
    return html;
}

// 우측: 오류 카드 표시
function displayErrorCards(highlights) {
    const errorCountBadge = document.getElementById('errorCountBadge');
    const errorCardsContainer = document.getElementById('errorCardsContainer');
    
    errorCountBadge.textContent = `${highlights.length}개`;
    errorCardsContainer.innerHTML = '';
    
    if (highlights.length === 0) {
        errorCardsContainer.innerHTML = `
            <div style="text-align: center; padding: 60px 20px; color: var(--success-color);">
                <div style="font-size: 3rem; margin-bottom: 15px;">✅</div>
                <div style="font-size: 1.2rem; font-weight: 600;">수정이 필요한 항목이 없습니다!</div>
            </div>
        `;
        return;
    }
    
    highlights.forEach((highlight, index) => {
        const card = document.createElement('div');
        card.className = 'error-card';
        card.setAttribute('data-highlight-index', index);
        
        // 법적 근거 HTML 생성
        let legalReferencesHtml = '';
        if (highlight.legal_references && highlight.legal_references.length > 0) {
            legalReferencesHtml = `
                <div class="legal-references">
                    <div class="legal-references-header">
                        📋 법적 근거
                    </div>
                    ${highlight.legal_references.map(ref => `
                        <div class="legal-reference-item">
                            <div class="legal-reference-title">${ref.reference}</div>
                            <div class="legal-reference-summary">${ref.summary}</div>
                        </div>
                    `).join('')}
                </div>
            `;
        }
        
        card.innerHTML = `
            <div class="error-card-header">
                <span class="error-indicator ${highlight.error_type}"></span>
                <div class="error-card-content">
                    <div class="error-field">${highlight.field || '필드 미상'}</div>
                    <div class="error-path">${highlight.path}</div>
                </div>
            </div>
            
            <div class="error-correction">
                <div class="error-original">
                    입력 내용: <span class="error-original-text">${highlight.original_value}</span>
                </div>
                <div class="error-suggested">
                    대치어: <span class="error-suggested-text">${highlight.suggested_value}</span>
                </div>
            </div>
            
            ${highlight.message ? `<div class="error-message">💡 ${highlight.message}</div>` : ''}
            
            ${legalReferencesHtml}
            
            <div class="error-actions">
                <button class="btn-apply" onclick="applyCorrection(${index})">적용</button>
                <button class="btn-report" onclick="reportError(${index})" title="오류 제보">📮</button>
            </div>
        `;
        
        // 클릭 시 원본 문서의 해당 위치로 스크롤
        card.addEventListener('click', (e) => {
            if (!e.target.classList.contains('btn-apply') && !e.target.classList.contains('btn-report')) {
                highlightInDocument(index);
            }
        });
        
        errorCardsContainer.appendChild(card);
    });
}

// 수정 적용
window.applyCorrection = function(index) {
    const card = document.querySelector(`.error-card[data-highlight-index="${index}"]`);
    if (!card) return;
    
    const btn = card.querySelector('.btn-apply');
    btn.classList.add('applied');
    btn.textContent = '적용됨';
    btn.disabled = true;
    
    card.style.opacity = '0.6';
    card.style.borderColor = '#28a745';
    
    showNotification('수정이 적용되었습니다!', 'success');
};

// 오류 제보
window.reportError = function(index) {
    showNotification('오류 제보 기능은 준비 중입니다.', 'info');
};

// 원본 문서에서 하이라이트
function highlightInDocument(index) {
    const highlights = document.querySelectorAll('.original-document .highlight');
    if (highlights[index]) {
        highlights[index].scrollIntoView({ behavior: 'smooth', block: 'center' });
        highlights[index].style.animation = 'pulse 0.5s ease-in-out 2';
    }
}

// (이전 함수들은 맞춤법 검사 스타일로 대체되었습니다)

// FDA 라벨 HTML 생성
function generateFDALabel(label) {
    const nutrients = label.nutrients || {};
    
    return `
        <div class="label-title">Nutrition Facts</div>
        <div class="label-serving">
            <strong>Serving Size:</strong> ${label.serving_size || 'N/A'}<br>
            <strong>Servings Per Container:</strong> ${label.servings_per_container || 'N/A'}
        </div>
        <div class="label-calories">
            <strong>Calories</strong> ${label.calories || '0'}
        </div>
        <div class="label-dv-note">% Daily Value*</div>
        ${Object.entries(nutrients).map(([name, value]) => {
            // 들여쓰기 판단 (Sugars, Added Sugars 등)
            const isIndented = name.toLowerCase().includes('sugar') && name !== 'Total Sugars';
            return `
                <div class="label-nutrient ${isIndented ? 'indent' : ''}">
                    <span>${name} ${value}</span>
                    <span>${calculateDV(name, value)}</span>
                </div>
            `;
        }).join('')}
        <div class="label-ingredients">
            <strong>INGREDIENTS:</strong> ${label.ingredients.join(', ')}
        </div>
        ${label.allergens && label.allergens.length > 0 ? `
            <div class="label-ingredients">
                <strong>ALLERGENS:</strong> ${label.allergens.join(', ')}
            </div>
        ` : ''}
        <div class="label-reference">
            ${label.regulation_reference}
        </div>
    `;
}

// % Daily Value 계산 (간단한 예시)
function calculateDV(nutrientName, value) {
    // 실제로는 더 정확한 계산이 필요합니다
    const amount = parseFloat(value);
    if (isNaN(amount)) return '';
    
    const dvMap = {
        'Total Carbohydrate': 275,
        'Sodium': 2300,
        'Total Fat': 78,
        'Saturated Fat': 20,
        'Protein': 50,
        'Added Sugars': 50
    };
    
    const dvValue = dvMap[nutrientName];
    if (!dvValue) return '';
    
    const percent = Math.round((amount / dvValue) * 100);
    return `${percent}%`;
}

// 리셋
function reset() {
    productNameInput.value = '';
    volumeInput.value = '';
    ingredientsInput.value = '';
    nutritionInfoInput.value = '';
    
    workflowSection.style.display = 'none';
    resultSection.style.display = 'none';
    
    window.scrollTo({ top: 0, behavior: 'smooth' });
}

// 알림 표시
function showNotification(message, type = 'info') {
    // 간단한 알림 (실제로는 toast 라이브러리 사용 권장)
    const colors = {
        success: '#10b981',
        error: '#ef4444',
        info: '#3b82f6'
    };
    
    const notification = document.createElement('div');
    notification.style.cssText = `
        position: fixed;
        top: 20px;
        right: 20px;
        background: ${colors[type]};
        color: white;
        padding: 16px 24px;
        border-radius: 8px;
        box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        z-index: 10000;
        font-weight: 600;
        animation: slideIn 0.3s ease-out;
    `;
    notification.textContent = message;
    
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.style.animation = 'slideOut 0.3s ease-out';
        setTimeout(() => notification.remove(), 300);
    }, 3000);
}

// 유틸리티: sleep
function sleep(ms) {
    return new Promise(resolve => setTimeout(resolve, ms));
}

// 애니메이션 CSS 추가
const style = document.createElement('style');
style.textContent = `
    @keyframes slideIn {
        from {
            transform: translateX(100%);
            opacity: 0;
        }
        to {
            transform: translateX(0);
            opacity: 1;
        }
    }
    
    @keyframes slideOut {
        from {
            transform: translateX(0);
            opacity: 1;
        }
        to {
            transform: translateX(100%);
            opacity: 0;
        }
    }
`;
document.head.appendChild(style);

