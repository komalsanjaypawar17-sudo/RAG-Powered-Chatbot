// App State Management
let appState = {
    connectionId: "tenant_acme",
    userRoles: ["LEGAL_DEPT"],
    activeContracts: [],
    currentCitations: {}
};

// DOM Elements
const connectionIdInput = document.getElementById("connection-id");
const userRolesInput = document.getElementById("user-roles");
const saveContextBtn = document.getElementById("save-context-btn");

const dropZone = document.getElementById("drop-zone");
const fileInput = document.getElementById("file-input");
const fileNameDisplay = document.getElementById("file-name-display");
const uploadPermissions = document.getElementById("upload-permissions");
const uploadBtn = document.getElementById("upload-btn");

const contractsList = document.getElementById("contracts-list");

const runEvalBtn = document.getElementById("run-eval-btn");
const evalResultsContainer = document.getElementById("eval-results-container");
const metricPrecision = document.getElementById("metric-precision");
const metricLeak = document.getElementById("metric-leak");
const metricLatency = document.getElementById("metric-latency");

const activeTenantBadge = document.getElementById("active-tenant-badge");
const activeRolesBadge = document.getElementById("active-roles-badge");

const chatMessages = document.getElementById("chat-messages");
const chatInput = document.getElementById("chat-input");
const sendBtn = document.getElementById("send-btn");
const clearChatBtn = document.getElementById("clear-chat-btn");

const citationDrawer = document.getElementById("citation-drawer");
const drawerContent = document.getElementById("drawer-content");
const closeDrawerBtn = document.getElementById("close-drawer-btn");

// Initialization
document.addEventListener("DOMContentLoaded", () => {
    loadSecurityContext();
    fetchContracts();
    setupEventListeners();
});

// Event Listeners Configuration
function setupEventListeners() {
    // Security Context
    saveContextBtn.addEventListener("click", () => {
        const tenant = connectionIdInput.value.strip ? connectionIdInput.value.strip() : connectionIdInput.value.trim();
        const rolesText = userRolesInput.value.strip ? userRolesInput.value.strip() : userRolesInput.value.trim();
        
        if (!tenant) {
            alert("Tenant Connection ID is required.");
            return;
        }
        
        appState.connectionId = tenant;
        appState.userRoles = rolesText.split(",").map(r => r.trim()).filter(r => r.length > 0);
        
        // Update UI badges
        activeTenantBadge.textContent = `Tenant: ${appState.connectionId}`;
        activeRolesBadge.textContent = `Roles: ${appState.userRoles.join(", ")}`;
        
        // Clear chat & reload contracts
        clearChat();
        fetchContracts();
    });
    
    // File Ingestion Drop Zone
    dropZone.addEventListener("click", () => fileInput.click());
    
    dropZone.addEventListener("dragover", (e) => {
        e.preventDefault();
        dropZone.style.borderColor = "var(--primary-color)";
    });
    
    dropZone.addEventListener("dragleave", () => {
        dropZone.style.borderColor = "var(--border-color)";
    });
    
    dropZone.addEventListener("drop", (e) => {
        e.preventDefault();
        dropZone.style.borderColor = "var(--border-color)";
        if (e.dataTransfer.files.length > 0) {
            handleFileSelect(e.dataTransfer.files[0]);
        }
    });
    
    fileInput.addEventListener("change", (e) => {
        if (e.target.files.length > 0) {
            handleFileSelect(e.target.files[0]);
        }
    });
    
    // Ingestion execution
    uploadBtn.addEventListener("click", uploadFile);
    
    // Chat Actions
    sendBtn.addEventListener("click", sendChatMessage);
    chatInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendChatMessage();
        }
    });
    
    clearChatBtn.addEventListener("click", clearChat);
    
    // Citation Drawer close
    closeDrawerBtn.addEventListener("click", () => {
        citationDrawer.classList.remove("open");
    });
    
    // Run evaluation Golden Test set
    runEvalBtn.addEventListener("click", runGoldenTestSet);
}

// Ingestion Functions
function handleFileSelect(file) {
    fileNameDisplay.textContent = file.name;
    uploadBtn.disabled = false;
}

async function uploadFile() {
    const file = fileInput.files[0];
    if (!file) return;
    
    uploadBtn.disabled = true;
    uploadBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Processing...`;
    
    const formData = new FormData();
    formData.append("file", file);
    formData.append("connection_id", appState.connectionId);
    formData.append("permissions", uploadPermissions.value.trim());
    
    try {
        const response = await fetch("/api/ingest", {
            method: "POST",
            body: formData
        });
        
        const data = await response.json();
        if (response.ok) {
            appendSystemMessage(`<strong>Ingestion Success</strong>: Successfully processed and indexed <strong>${file.name}</strong> (${data.details.parent_clauses_count} clauses, ${data.details.child_chunks_count} child vectors).`);
            
            // Reset upload inputs
            fileInput.value = "";
            fileNameDisplay.textContent = "No file selected";
            uploadBtn.disabled = true;
            
            fetchContracts();
        } else {
            appendSystemMessage(`<strong>Ingestion Error</strong>: ${data.detail || "Unknown error occurred."}`, "error");
        }
    } catch (err) {
        appendSystemMessage(`<strong>Network Error</strong>: Failed to connect to server for ingestion: ${err.message}`, "error");
    } finally {
        uploadBtn.innerHTML = `<i class="fa-solid fa-bolt"></i> Process Document`;
    }
}

// Fetch Contracts List
async function fetchContracts() {
    contractsList.innerHTML = `<div class="loading-placeholder"><i class="fa-solid fa-circle-notch fa-spin"></i> Loading...</div>`;
    
    try {
        const response = await fetch(`/api/contracts?connection_id=${appState.connectionId}`);
        const data = await response.json();
        
        if (response.ok && data.contracts && data.contracts.length > 0) {
            appState.activeContracts = data.contracts;
            contractsList.innerHTML = "";
            
            data.contracts.forEach(c => {
                const item = document.createElement("div");
                item.className = "contract-item";
                item.innerHTML = `
                    <div class="contract-info">
                        <div class="contract-name" title="${c.doc_name}">${c.doc_name}</div>
                        <div class="contract-meta">Jurisdiction: ${c.jurisdiction} | v${c.version}</div>
                    </div>
                `;
                contractsList.appendChild(item);
            });
        } else {
            contractsList.innerHTML = `<div class="section-desc">No contracts found for current tenant.</div>`;
        }
    } catch (err) {
        contractsList.innerHTML = `<div class="section-desc" style="color: #ef4444;">Error loading contracts.</div>`;
    }
}

// Chat Functions
async function sendChatMessage() {
    const query = chatInput.value.trim();
    if (!query) return;
    
    // Add user message to screen
    appendUserMessage(query);
    chatInput.value = "";
    
    // Add loading placeholder
    const loadingMessageId = appendLoadingMessage();
    
    try {
        const response = await fetch("/api/query", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                query: query,
                connection_id: appState.connectionId,
                user_roles: appState.userRoles
            })
        });
        
        const data = await response.json();
        removeMessage(loadingMessageId);
        
        if (response.ok) {
            appendBotMessage(data);
        } else {
            appendSystemMessage(`<strong>Query Error</strong>: ${data.detail || "Unknown error."}`, "error");
        }
    } catch (err) {
        removeMessage(loadingMessageId);
        appendSystemMessage(`<strong>Network Error</strong>: Failed to execute query: ${err.message}`, "error");
    }
}

function appendUserMessage(text) {
    const msg = document.createElement("div");
    msg.className = "message user";
    msg.innerHTML = `
        <div class="avatar"><i class="fa-solid fa-user"></i></div>
        <div class="message-content">
            <p>${escapeHtml(text)}</p>
        </div>
    `;
    chatMessages.appendChild(msg);
    scrollToBottom();
}

function appendSystemMessage(htmlText, type = "info") {
    const msg = document.createElement("div");
    msg.className = `message system-message ${type}`;
    msg.innerHTML = `
        <div class="avatar"><i class="fa-solid fa-circle-info"></i></div>
        <div class="message-content" style="${type === 'error' ? 'border-color: #ef4444; background: rgba(239,68,68,0.05);' : ''}">
            <p>${htmlText}</p>
        </div>
    `;
    chatMessages.appendChild(msg);
    scrollToBottom();
}

function appendLoadingMessage() {
    const id = "loading_" + Date.now();
    const msg = document.createElement("div");
    msg.className = "message bot";
    msg.id = id;
    msg.innerHTML = `
        <div class="avatar"><i class="fa-solid fa-robot"></i></div>
        <div class="message-content">
            <p><i class="fa-solid fa-circle-notch fa-spin"></i> Retrieving clauses & generating answer...</p>
        </div>
    `;
    chatMessages.appendChild(msg);
    scrollToBottom();
    return id;
}

function removeMessage(id) {
    const element = document.getElementById(id);
    if (element) element.remove();
}

function appendBotMessage(data) {
    const citations = data.citations || [];
    
    // Store citations in appState for inspection
    const msgIndex = Date.now();
    appState.currentCitations[msgIndex] = citations;
    
    // Parse markdown bold and newlines
    let formattedAnswer = formatMarkdown(data.answer);
    
    // Format response and inject citations inline or at the end
    const msg = document.createElement("div");
    msg.className = "message bot";
    
    let citationsHtml = "";
    if (citations.length > 0) {
        citationsHtml = `<div class="message-citations" style="margin-top: 12px; display: flex; flex-wrap: wrap; gap: 6px;">`;
        citations.forEach((c, idx) => {
            citationsHtml += `<span class="citation-badge" onclick="inspectCitation('${msgIndex}', ${idx})"><i class="fa-solid fa-quote-left"></i> [${idx+1}] ${c.section || "General"}</span>`;
        });
        citationsHtml += `</div>`;
    }
    
    msg.innerHTML = `
        <div class="avatar"><i class="fa-solid fa-robot"></i></div>
        <div class="message-content">
            <p>${formattedAnswer}</p>
            ${citationsHtml}
            <div class="message-meta">
                <span><i class="fa-regular fa-clock"></i> Latency: ${data.latency_ms || 0}ms</span>
                ${citations.length > 0 ? `<span>• Grounded in ${citations.length} source clause(s)</span>` : ""}
            </div>
        </div>
    `;
    
    chatMessages.appendChild(msg);
    scrollToBottom();
}

function inspectCitation(msgIndex, citIndex) {
    const citations = appState.currentCitations[msgIndex];
    if (!citations || !citations[citIndex]) return;
    
    const c = citations[citIndex];
    
    drawerContent.innerHTML = `
        <div class="citation-card">
            <div class="cit-field">
                <span class="cit-label">Document Name</span>
                <span class="cit-value">${escapeHtml(c.doc_name)}</span>
            </div>
            <div class="cit-field" style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px;">
                <div>
                    <span class="cit-label">Version</span>
                    <span class="cit-value">${escapeHtml(c.version || "1.0")}</span>
                </div>
                <div>
                    <span class="cit-label">Jurisdiction</span>
                    <span class="cit-value">${escapeHtml(c.jurisdiction || "Unknown")}</span>
                </div>
            </div>
        </div>

        <div class="citation-card">
            <div class="cit-field" style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px;">
                <div>
                    <span class="cit-label">Section</span>
                    <span class="cit-value">${escapeHtml(c.section || "General")}</span>
                </div>
                <div>
                    <span class="cit-label">Page Number</span>
                    <span class="cit-value">Page ${c.page || 1}</span>
                </div>
            </div>
            <div class="cit-field" style="margin-top: 12px; display: flex; gap: 8px;">
                <span class="badge-clause">${escapeHtml(c.clause_type || "general")}</span>
                <span class="badge-confidence">Conf: ${c.confidence_score || 0.8}</span>
            </div>
        </div>

        <div class="citation-card">
            <div class="cit-field">
                <span class="cit-label">Source Clause Text Passage</span>
                <div class="cit-value-highlight">"${escapeHtml(c.exact_text)}"</div>
            </div>
        </div>
    `;
    
    citationDrawer.classList.add("open");
}

window.inspectCitation = inspectCitation; // Bind to window so inline onclick works

// Golden Test Set Evaluation Functions
async function runGoldenTestSet() {
    runEvalBtn.disabled = true;
    runEvalBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Running (100 QA)...`;
    evalResultsContainer.style.display = "none";
    
    try {
        const response = await fetch("/api/evaluate");
        const data = await response.json();
        
        if (response.ok) {
            // Populate metrics
            metricPrecision.textContent = `${(data.retrieval_precision * 100).toFixed(1)}%`;
            metricLeak.textContent = `${(data.tenant_leak_rate * 100).toFixed(1)}%`;
            metricLatency.textContent = `${Math.round(data.average_latency_ms)}ms`;
            
            evalResultsContainer.style.display = "block";
            
            appendSystemMessage(`<strong>Evaluation Suite Completed</strong>:<br>
                • Retrieval Precision: <strong>${(data.retrieval_precision * 100).toFixed(1)}%</strong> (Target >= 85%)<br>
                • Tenant Leakage Rate: <strong>${(data.tenant_leak_rate * 100).toFixed(1)}%</strong> (Target 0.0%)<br>
                • Wrong Contract Retrieval Rate: <strong>${(data.wrong_contract_retrieval_rate * 100).toFixed(1)}%</strong> (Target < 5%)<br>
                • Average Latency: <strong>${data.average_latency_ms.toFixed(1)}ms</strong>`);
        } else {
            alert(`Evaluation run failed: ${data.detail || "Unknown error."}`);
        }
    } catch (err) {
        alert(`Evaluation run encountered a network error: ${err.message}`);
    } finally {
        runEvalBtn.disabled = false;
        runEvalBtn.innerHTML = `<i class="fa-solid fa-play"></i> Run Golden Test Set`;
    }
}

// Utility Helpers
function clearChat() {
    chatMessages.innerHTML = `
        <div class="message system-message">
            <div class="avatar"><i class="fa-solid fa-robot"></i></div>
            <div class="message-content">
                <h3>Context Refreshed</h3>
                <p>Chat cleared. Security context updated to <strong>${appState.connectionId}</strong> with roles <strong>${appState.userRoles.join(", ")}</strong>.</p>
            </div>
        </div>
    `;
    citationDrawer.classList.remove("open");
}

function loadSecurityContext() {
    appState.connectionId = connectionIdInput.value.trim();
    appState.userRoles = userRolesInput.value.split(",").map(r => r.trim()).filter(r => r.length > 0);
}

function scrollToBottom() {
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function escapeHtml(str) {
    if (!str) return "";
    return str.toString()
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function formatMarkdown(text) {
    if (!text) return "";
    let escaped = escapeHtml(text);
    
    // Handle bolding: **text**
    escaped = escaped.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
    
    // Handle list items: * item
    escaped = escaped.replace(/^\* (.*?)$/gm, "• $1");
    
    // Handle newlines
    escaped = escaped.replace(/\n/g, "<br>");
    
    return escaped;
}
