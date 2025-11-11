// 전역 상태
let currentFileId = null;
let historyOffset = 0;
const HISTORY_LIMIT = 10;

// DOM 로드 완료 시
document.addEventListener('DOMContentLoaded', () => {
    initializeApp();
});

function initializeApp() {
    // 통계 로드
    loadStatistics();
    
    // 이력 로드
    loadHistory();
    
    // 이벤트 리스너 설정
    setupEventListeners();
}

function setupEventListeners() {
    const uploadArea = document.getElementById('uploadArea');
    const fileInput = document.getElementById('fileInput');
    const checkBtn = document.getElementById('checkBtn');
    const loadMoreBtn = document.getElementById('loadMoreBtn');
    
    // 업로드 영역 클릭
    uploadArea.addEventListener('click', () => {
        fileInput.click();
    });
    
    // 파일 선택
    fileInput.addEventListener('change', handleFileSelect);
    
    // 드래그 앤 드롭
    uploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadArea.classList.add('drag-over');
    });
    
    uploadArea.addEventListener('dragleave', () => {
        uploadArea.classList.remove('drag-over');
    });
    
    uploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadArea.classList.remove('drag-over');
        
        if (e.dataTransfer.files.length > 0) {
            fileInput.files = e.dataTransfer.files;
            handleFileSelect();
        }
    });
    
    // 검사 버튼
    checkBtn.addEventListener('click', startCheck);
    
    // 더 보기 버튼
    loadMoreBtn.addEventListener('click', loadMoreHistory);
}

async function handleFileSelect() {
    const fileInput = document.getElementById('fileInput');
    const checkBtn = document.getElementById('checkBtn');
    const uploadArea = document.getElementById('uploadArea');
    
    if (fileInput.files.length === 0) return;
    
    const file = fileInput.files[0];
    
    // 파일 업로드
    try {
        uploadArea.innerHTML = '<div class="spinner"></div><p>업로드 중...</p>';
        checkBtn.disabled = true;
        
        const formData = new FormData();
        formData.append('file', file);
        
        const response = await fetch('/api/upload', {
            method: 'POST',
            body: formData
        });
        
        const result = await response.json();
        
        if (result.success) {
            currentFileId = result.file_id;
            uploadArea.innerHTML = `
                <div class="upload-prompt">
                    <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                        <path d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                    </svg>
                    <p style="color: #10b981; font-weight: 600;">✅ ${result.filename}</p>
                    <p class="upload-hint">업로드 완료</p>
                </div>
            `;
            checkBtn.disabled = false;
        } else {
            throw new Error('업로드 실패');
        }
    } catch (error) {
        alert('파일 업로드 중 오류가 발생했습니다: ' + error.message);
        resetUploadArea();
    }
}

function resetUploadArea() {
    const uploadArea = document.getElementById('uploadArea');
    uploadArea.innerHTML = `
        <div class="upload-prompt">
            <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
                <polyline points="17 8 12 3 7 8"></polyline>
                <line x1="12" y1="3" x2="12" y2="15"></line>
            </svg>
            <p>클릭하거나 파일을 드래그하여 업로드</p>
            <p class="upload-hint">JPG, PNG, BMP 지원</p>
        </div>
    `;
}

async function startCheck() {
    if (!currentFileId) {
        alert('먼저 이미지를 업로드해주세요.');
        return;
    }
    
    // UI 업데이트
    document.getElementById('loadingSection').style.display = 'block';
    document.getElementById('resultSection').style.display = 'none';
    document.getElementById('checkBtn').disabled = true;
    
    // 검사 실행
    try {
        const response = await fetch(`/api/check/${currentFileId}`, {
            method: 'POST'
        });
        
        const result = await response.json();
        
        if (result.success) {
            displayResult(result);
            loadStatistics(); // 통계 갱신
            loadHistory(); // 이력 갱신
        } else {
            throw new Error(result.detail || '검사 실패');
        }
    } catch (error) {
        alert('검사 중 오류가 발생했습니다: ' + error.message);
    } finally {
        document.getElementById('loadingSection').style.display = 'none';
        document.getElementById('checkBtn').disabled = false;
    }
}

function displayResult(result) {
    const analysis = result.analysis;
    
    // 결과 섹션 표시
    document.getElementById('resultSection').style.display = 'block';
    
    // 점수
    document.getElementById('resultScore').textContent = analysis.compliance_score;
    
    // 상태
    const statusEl = document.getElementById('resultStatus');
    if (analysis.is_compliant) {
        statusEl.textContent = '✅ 규정 준수';
        statusEl.style.color = '#10b981';
    } else {
        statusEl.textContent = '⚠️ 부적합';
        statusEl.style.color = '#ef4444';
    }
    
    // 종합 평가
    document.getElementById('resultSummary').textContent = analysis.summary || '평가 없음';
    
    // 발견된 문제점
    const issuesBox = document.getElementById('issuesBox');
    const issuesList = document.getElementById('issuesList');
    
    if (analysis.findings && analysis.findings.length > 0) {
        issuesBox.style.display = 'block';
        issuesList.innerHTML = '';
        
        analysis.findings.forEach(finding => {
            const li = document.createElement('li');
            li.className = `severity-${finding.severity || 'medium'}`;
            
            const badge = document.createElement('span');
            badge.className = `issue-badge ${finding.severity || 'medium'}`;
            badge.textContent = (finding.severity || 'medium').toUpperCase();
            
            const text = document.createElement('div');
            text.className = 'issue-text';
            text.textContent = finding.issue || '문제점';
            
            li.appendChild(badge);
            li.appendChild(text);
            
            if (finding.regulation) {
                const regulation = document.createElement('div');
                regulation.className = 'issue-regulation';
                regulation.textContent = `📋 관련 규정: ${finding.regulation}`;
                li.appendChild(regulation);
            }
            
            issuesList.appendChild(li);
        });
    } else {
        issuesBox.style.display = 'none';
    }
    
    // 개선 권장사항
    const recommendationsBox = document.getElementById('recommendationsBox');
    const recommendationsList = document.getElementById('recommendationsList');
    
    if (analysis.recommendations && analysis.recommendations.length > 0) {
        recommendationsBox.style.display = 'block';
        recommendationsList.innerHTML = '';
        
        analysis.recommendations.forEach(rec => {
            const li = document.createElement('li');
            li.textContent = rec;
            recommendationsList.appendChild(li);
        });
    } else {
        recommendationsBox.style.display = 'none';
    }
    
    // 추출된 텍스트
    document.getElementById('extractedText').textContent = result.extracted_text || '추출된 텍스트 없음';
    
    // 결과로 스크롤
    document.getElementById('resultSection').scrollIntoView({ behavior: 'smooth' });
}

async function loadStatistics() {
    try {
        const response = await fetch('/api/statistics');
        const data = await response.json();
        
        if (data.success) {
            const stats = data.statistics;
            document.getElementById('totalChecks').textContent = stats.total_checks;
            document.getElementById('avgScore').textContent = stats.average_score;
            document.getElementById('complianceRate').textContent = `${stats.compliance_rate}%`;
        }
    } catch (error) {
        console.error('통계 로드 실패:', error);
    }
}

async function loadHistory(reset = false) {
    if (reset) {
        historyOffset = 0;
    }
    
    try {
        const response = await fetch(`/api/history?limit=${HISTORY_LIMIT}&offset=${historyOffset}`);
        const data = await response.json();
        
        if (data.success) {
            const historyList = document.getElementById('historyList');
            
            if (reset) {
                historyList.innerHTML = '';
            }
            
            if (data.records.length === 0 && historyOffset === 0) {
                historyList.innerHTML = '<p class="loading-text">검사 이력이 없습니다</p>';
                return;
            }
            
            data.records.forEach(record => {
                const item = createHistoryItem(record);
                historyList.appendChild(item);
            });
            
            // 더 보기 버튼 표시 여부
            const loadMoreBtn = document.getElementById('loadMoreBtn');
            if (historyOffset + HISTORY_LIMIT < data.total) {
                loadMoreBtn.style.display = 'block';
            } else {
                loadMoreBtn.style.display = 'none';
            }
        }
    } catch (error) {
        console.error('이력 로드 실패:', error);
        document.getElementById('historyList').innerHTML = 
            '<p class="loading-text">이력을 불러올 수 없습니다</p>';
    }
}

function createHistoryItem(record) {
    const item = document.createElement('div');
    item.className = 'history-item';
    item.onclick = () => showHistoryDetail(record.id);
    
    const header = document.createElement('div');
    header.className = 'history-header';
    
    const filename = document.createElement('div');
    filename.className = 'history-filename';
    filename.textContent = record.image_name;
    
    const score = document.createElement('div');
    score.className = 'history-score';
    score.textContent = `${record.compliance_score}/100`;
    
    header.appendChild(filename);
    header.appendChild(score);
    
    const info = document.createElement('div');
    info.className = 'history-info';
    
    const date = new Date(record.checked_at);
    const dateStr = date.toLocaleString('ko-KR');
    
    info.innerHTML = `
        <span>📅 ${dateStr}</span>
        <span class="history-issues">⚠️ 문제: ${record.issues_count}개</span>
    `;
    
    item.appendChild(header);
    item.appendChild(info);
    
    return item;
}

async function showHistoryDetail(checkId) {
    try {
        const response = await fetch(`/api/check/${checkId}`);
        const data = await response.json();
        
        if (data.success) {
            // 결과를 표시하기 위해 기존 displayResult 재사용
            displayResult({
                extracted_text: data.extracted_text,
                analysis: {
                    compliance_score: data.compliance_score,
                    is_compliant: data.is_compliant,
                    summary: data.summary,
                    findings: data.findings,
                    recommendations: data.recommendations
                }
            });
        }
    } catch (error) {
        alert('이력 상세 조회 실패: ' + error.message);
    }
}

function loadMoreHistory() {
    historyOffset += HISTORY_LIMIT;
    loadHistory(false);
}

