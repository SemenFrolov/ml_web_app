const form = document.getElementById('calculation-form');
const button = document.getElementById('calculate-button');
const resultValue = document.getElementById('result-value');
const resultContext = document.getElementById('result-context');
const warning = document.getElementById('warning');
const error = document.getElementById('error');
const validationSummary = document.getElementById('validation-summary');
const historyMessage = document.getElementById('history-message');
const historyTable = document.getElementById('history-table');
const historyBody = document.getElementById('history-body');
const retryHistory = document.getElementById('retry-history');
const clearHistoryButton = document.getElementById('clear-history');
const fields = [
    { name: 'x1', min: 10, max: 30 },
    { name: 'x2', min: 20, max: 50 }
].map(field => ({
    ...field,
    input: form.elements[field.name],
    feedback: document.getElementById(`feedback-${field.name}`),
    touched: false
}));
const numberPattern = /^[+-]?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+)(?:[eE][+-]?[0-9]+)?$/;
const inputLimit = 1_000_000;
let submitting = false;
let historyVersion = 0;
let historyCount = 0;
let clearingHistory = false;

function updateClearButton() {
    clearHistoryButton.disabled = historyCount === 0 || submitting || clearingHistory;
}

function formatNumber(value) {
    const magnitude = Math.abs(value);
    const notation = magnitude >= 1e12 || (magnitude > 0 && magnitude < 1e-6) ? 'scientific' : 'standard';
    return value.toLocaleString('ru-RU', { maximumSignificantDigits: 10, notation });
}

function readNumber(field) {
    const text = field.input.value.trim();
    if (!text) return { error: `Введите ${field.name.toUpperCase()}.` };
    if (text.length > 64) return { error: 'Не более 64 символов в числе.' };
    if (!numberPattern.test(text)) return { error: 'Введите число, например 20,5.' };
    const value = Number(text.replace(',', '.'));
    if (!Number.isFinite(value)) return { error: 'Введите конечное число.' };
    if (value < -inputLimit || value > inputLimit) {
        return { error: 'Введите число от -1 000 000 до 1 000 000 включительно.' };
    }
    return { value };
}

function showFieldError(field, message) {
    field.input.setAttribute('aria-invalid', 'true');
    field.feedback.className = 'field-feedback is-error';
    field.feedback.textContent = message;
}

function validateField(field) {
    const parsed = readNumber(field);
    field.input.removeAttribute('aria-invalid');
    field.feedback.className = 'field-feedback';
    field.feedback.textContent = `Диапазон обучения: ${field.min}–${field.max}`;
    if (parsed.error && field.touched) {
        showFieldError(field, parsed.error);
    } else if (parsed.value < field.min || parsed.value > field.max) {
        field.feedback.className = 'field-feedback is-warning';
        field.feedback.textContent = `Вне диапазона обучения: ${field.min}–${field.max}`;
    }
    return parsed;
}

function resetResult() {
    resultValue.textContent = '—';
    resultValue.classList.add('is-empty');
    resultContext.textContent = 'Введите параметры и нажмите «Рассчитать».';
    warning.hidden = true;
}

async function request(url, options = {}) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 15000);
    try {
        const response = await fetch(url, { ...options, signal: controller.signal });
        const data = await response.json().catch(failure => {
            if (failure.name === 'AbortError') throw failure;
            return null;
        });
        if (!response.ok || data === null) {
            const failure = new Error(typeof data?.detail === 'string' ? data.detail : 'Не удалось получить ответ сервера. Попробуйте еще раз.');
            failure.fields = data?.fields;
            throw failure;
        }
        return data;
    } catch (failure) {
        if (failure.name === 'AbortError') {
            const timeoutError = new Error('Сервер не ответил вовремя. Обновите историю, чтобы проверить результат операции.');
            timeoutError.timedOut = true;
            throw timeoutError;
        }
        if (failure instanceof TypeError) throw new Error('Нет связи с сервером. Проверьте подключение и повторите попытку.');
        throw failure;
    } finally {
        clearTimeout(timeout);
    }
}

async function loadHistory() {
    if (clearingHistory) return;
    const version = ++historyVersion;
    retryHistory.disabled = true;
    try {
        const history = await request('/api/history');
        if (version !== historyVersion) return;
        const rows = document.createDocumentFragment();
        for (const item of history) {
            const row = document.createElement('tr');
            const values = [
                [item.id, 'id-column'],
                [new Date(item.created_at).toLocaleString('ru-RU'), ''],
                [formatNumber(item.x1), 'numeric'],
                [formatNumber(item.x2), 'numeric'],
                [formatNumber(item.y), 'numeric result-cell'],
                [item.is_out_of_range ? 'Вне диапазона' : 'В диапазоне', `status-column ${item.is_out_of_range ? 'status-warning' : 'status-ok'}`]
            ];
            for (const [value, className] of values) {
                const cell = document.createElement('td');
                cell.textContent = value;
                cell.className = className;
                row.appendChild(cell);
            }
            rows.appendChild(row);
        }
        historyBody.replaceChildren(rows);
        historyCount = history.length;
        historyTable.scrollTop = 0;
        updateClearButton();
        historyMessage.hidden = history.length > 0;
        historyMessage.textContent = 'Расчетов пока нет. Первый результат появится здесь.';
        historyTable.hidden = history.length === 0;
        retryHistory.hidden = true;
    } catch (failure) {
        if (version !== historyVersion) return;
        historyTable.hidden = true;
        historyMessage.hidden = false;
        historyMessage.textContent = 'Не удалось загрузить историю. Попробуйте обновить ее.';
        retryHistory.hidden = false;
    } finally {
        if (version === historyVersion) retryHistory.disabled = false;
    }
}

async function clearHistory() {
    if (clearingHistory || submitting || historyCount === 0) return;
    if (!window.confirm('Удалить всю историю расчетов? Все сохраненные записи будут удалены без возможности восстановления.')) return;
    clearingHistory = true;
    historyVersion++;
    updateClearButton();
    clearHistoryButton.textContent = 'Очищаем…';
    button.disabled = true;
    retryHistory.disabled = true;
    try {
        await request('/api/history', { method: 'DELETE' });
        historyCount = 0;
        historyBody.replaceChildren();
        historyTable.hidden = true;
        historyMessage.hidden = false;
        historyMessage.textContent = 'История очищена.';
        retryHistory.hidden = true;
    } catch (failure) {
        historyMessage.hidden = false;
        historyMessage.textContent = failure.message;
        retryHistory.hidden = false;
    } finally {
        clearingHistory = false;
        clearHistoryButton.textContent = 'Очистить';
        updateClearButton();
        button.disabled = false;
        retryHistory.disabled = false;
    }
}

for (const field of fields) {
    field.input.addEventListener('blur', () => {
        field.touched = true;
        validateField(field);
    });
    field.input.addEventListener('input', () => {
        validateField(field);
        validationSummary.textContent = '';
        error.hidden = true;
        resetResult();
    });
}

form.addEventListener('submit', async event => {
    event.preventDefault();
    if (submitting || clearingHistory) return;
    error.hidden = true;
    validationSummary.textContent = '';
    const payload = {};
    let firstInvalid;
    for (const field of fields) {
        field.touched = true;
        const parsed = validateField(field);
        if (parsed.error) firstInvalid ??= field;
        else payload[field.name] = parsed.value;
    }
    if (firstInvalid) {
        resetResult();
        validationSummary.textContent = 'Проверьте выделенные поля.';
        firstInvalid.input.focus();
        return;
    }
    submitting = true;
    updateClearButton();
    button.disabled = true;
    button.textContent = 'Считаем…';
    form.setAttribute('aria-busy', 'true');
    fields.forEach(field => { field.input.readOnly = true; });
    resetResult();
    resultContext.textContent = 'Выполняется расчет…';
    try {
        const data = await request('/api/calculate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        resultValue.textContent = formatNumber(data.y);
        resultValue.classList.remove('is-empty');
        resultContext.textContent = `X1 = ${formatNumber(data.x1)} · X2 = ${formatNumber(data.x2)}`;
        warning.textContent = data.warnings.join('\n');
        warning.hidden = data.warnings.length === 0;
        void loadHistory();
    } catch (failure) {
        resetResult();
        error.textContent = failure.message;
        error.hidden = false;
        if (failure.timedOut) retryHistory.hidden = false;
        for (const field of fields) {
            if (typeof failure.fields?.[field.name] === 'string') showFieldError(field, failure.fields[field.name]);
        }
    } finally {
        submitting = false;
        updateClearButton();
        button.disabled = false;
        button.textContent = 'Рассчитать';
        form.removeAttribute('aria-busy');
        fields.forEach(field => { field.input.readOnly = false; });
    }
});

retryHistory.addEventListener('click', loadHistory);
clearHistoryButton.addEventListener('click', clearHistory);
void loadHistory();
