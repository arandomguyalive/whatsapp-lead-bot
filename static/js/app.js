/**
 * WhatsApp Lead Automation Engine — Frontend Application Logic
 * Manages WebSocket chat, real-time CRM updates, audio alerts, and simulation controls.
 */

// State variables
let currentPhone = "+919876543210";
let currentName = "Rajesh Kumar";
let ws = null;
let soundEnabled = true;
let audioContext = null;

// DOM Elements
const chatMessagesContainer = document.getElementById("chat-messages-container");
const chatInput = document.getElementById("chat-input");
const btnSend = document.getElementById("btn-send-message");
const quickRepliesBar = document.getElementById("quick-replies-bar");
const waStatusText = document.getElementById("wa-status-text");
const btnToggleSound = document.getElementById("btn-toggle-sound");
const soundIcon = document.getElementById("sound-icon");
const btnResetChat = document.getElementById("btn-reset-chat");
const btnSeedData = document.getElementById("btn-seed-data");

// Tab Elements
const tabButtons = document.querySelectorAll(".tab-btn");
const tabContents = document.querySelectorAll(".tab-content");
const crmTableBody = document.getElementById("crm-table-body");
const crmTotalCount = document.getElementById("crm-total-count");
const crmSearchInput = document.getElementById("crm-search-input");
const btnRefreshCrm = document.getElementById("btn-refresh-crm");

// Webhook Tester Elements
const btnSendWebhook = document.getElementById("btn-send-webhook-payload");
const webhookPayloadArea = document.getElementById("webhook-json-payload");
const webhookStatus = document.getElementById("webhook-test-status");
const webhookResponseBox = document.getElementById("webhook-response-box");

// -------------------------------------------------------------
// Audio Feedback (Synthesized pop sound via Web Audio API)
// -------------------------------------------------------------
function playMessagePop() {
    if (!soundEnabled) return;
    try {
        if (!audioContext) {
            audioContext = new (window.AudioContext || window.webkitAudioContext)();
        }
        if (audioContext.state === 'suspended') {
            audioContext.resume();
        }
        const osc = audioContext.createOscillator();
        const gain = audioContext.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(587.33, audioContext.currentTime); // D5
        osc.frequency.exponentialRampToValueAtTime(880, audioContext.currentTime + 0.08); // A5
        gain.gain.setValueAtTime(0.12, audioContext.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, audioContext.currentTime + 0.12);
        osc.connect(gain);
        gain.connect(audioContext.destination);
        osc.start();
        osc.stop(audioContext.currentTime + 0.12);
    } catch (e) {
        // AudioContext blocked by browser policy until interaction
    }
}

// -------------------------------------------------------------
// WebSocket Connection
// -------------------------------------------------------------
function initWebSocket() {
    if (ws) {
        ws.close();
    }

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws/chat/${encodeURIComponent(currentPhone)}`;

    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        console.log(`[WS] Connected for phone: ${currentPhone}`);
        updateOnlineStatus(true);
    };

    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            handleIncomingWsEvent(data);
        } catch (err) {
            console.error("[WS Error] Parse error:", err);
        }
    };

    ws.onclose = () => {
        console.log("[WS] Disconnected. Reconnecting in 2s...");
        updateOnlineStatus(false);
        setTimeout(() => {
            if (!ws || ws.readyState === WebSocket.CLOSED) {
                initWebSocket();
            }
        }, 2000);
    };

    ws.onerror = (err) => {
        console.error("[WS] Socket error:", err);
    };
}

function updateOnlineStatus(isOnline) {
    if (isOnline) {
        waStatusText.innerHTML = `
            <span class="w-1.5 h-1.5 bg-emerald-300 rounded-full animate-pulse"></span>
            <span>Official Business Account • Online</span>
        `;
    } else {
        waStatusText.innerHTML = `
            <span class="w-1.5 h-1.5 bg-amber-300 rounded-full"></span>
            <span>Connecting...</span>
        `;
    }
}

// -------------------------------------------------------------
// Handle WS Events
// -------------------------------------------------------------
function handleIncomingWsEvent(data) {
    if (data.type === "init_sync") {
        chatMessagesContainer.innerHTML = `
            <div class="flex justify-center my-1">
                <span class="bg-slate-200/90 text-slate-700 text-[10px] font-semibold px-2.5 py-0.5 rounded shadow-sm">
                    TODAY • END-TO-END ENCRYPTED
                </span>
            </div>
        `;
        if (data.history && data.history.length > 0) {
            data.history.forEach((msg) => {
                if (msg.sender === "user") {
                    appendUserBubble(msg.text, new Date(msg.timestamp));
                } else {
                    const quicks = msg.metadata && msg.metadata.quick_replies ? msg.metadata.quick_replies : [];
                    appendBotBubble(msg.text, new Date(msg.timestamp));
                }
            });
        }
        if (data.lead) {
            updateCRMInspector(data.lead);
        }
    } else if (data.type === "typing") {
        toggleTypingIndicator(data.status);
    } else if (data.type === "user_message") {
        appendUserBubble(data.text);
        playMessagePop();
    } else if (data.type === "bot_response") {
        const resp = data.response;
        appendBotBubble(resp.text);
        renderQuickReplies(resp.quick_replies || []);
        playMessagePop();
        if (data.lead) {
            updateCRMInspector(data.lead);
        }
        refreshCRMTable();
    }
}

// -------------------------------------------------------------
// Message Bubble Renderers
// -------------------------------------------------------------
function formatWhatsAppText(rawText) {
    let formatted = rawText
        .replace(/\*(.*?)\*/g, "<strong>$1</strong>")
        .replace(/_(.*?)_/g, "<em>$1</em>")
        .replace(/\n/g, "<br>");
    return formatted;
}

function getCurrentTimeStr(date = new Date()) {
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function appendUserBubble(text, time = new Date()) {
    removeTypingIndicator();
    const bubble = document.createElement("div");
    bubble.className = "msg-bubble-out p-2.5 text-xs text-slate-900 shadow-sm animate-fade-in";
    bubble.innerHTML = `
        <div class="leading-relaxed break-words">${formatWhatsAppText(text)}</div>
        <div class="flex items-center justify-end gap-1 mt-1 text-[10px] text-slate-500">
            <span>${getCurrentTimeStr(time)}</span>
            <svg class="w-3.5 h-3.5 text-wa-checkBlue inline" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7M5 18l4 4L19 12"></path>
            </svg>
        </div>
    `;
    chatMessagesContainer.appendChild(bubble);
    scrollChatToBottom();
}

function appendBotBubble(text, time = new Date()) {
    removeTypingIndicator();
    const bubble = document.createElement("div");
    bubble.className = "msg-bubble-in p-2.5 text-xs text-slate-900 shadow-sm animate-fade-in";
    bubble.innerHTML = `
        <div class="leading-relaxed break-words">${formatWhatsAppText(text)}</div>
        <div class="flex items-center justify-end mt-1 text-[10px] text-slate-400">
            <span>${getCurrentTimeStr(time)}</span>
        </div>
    `;
    chatMessagesContainer.appendChild(bubble);
    scrollChatToBottom();
}

function toggleTypingIndicator(show) {
    removeTypingIndicator();
    if (show) {
        const ind = document.createElement("div");
        ind.id = "typing-indicator-box";
        ind.className = "typing-indicator my-1";
        ind.innerHTML = `
            <div class="typing-dot"></div>
            <div class="typing-dot"></div>
            <div class="typing-dot"></div>
        `;
        chatMessagesContainer.appendChild(ind);
        scrollChatToBottom();
    }
}

function removeTypingIndicator() {
    const existing = document.getElementById("typing-indicator-box");
    if (existing) existing.remove();
}

function renderQuickReplies(replies) {
    quickRepliesBar.innerHTML = "";
    if (!replies || replies.length === 0) return;

    replies.forEach((reply) => {
        const title = typeof reply === "string" ? reply : reply.title;
        const btn = document.createElement("button");
        btn.className = "quick-reply-chip";
        btn.innerHTML = `<span>${title}</span>`;
        btn.onclick = () => {
            sendMessage(title);
        };
        quickRepliesBar.appendChild(btn);
    });
}

function scrollChatToBottom() {
    chatMessagesContainer.scrollTop = chatMessagesContainer.scrollHeight;
}

// -------------------------------------------------------------
// Send Message
// -------------------------------------------------------------
function sendMessage(textToSend = null) {
    const text = textToSend || chatInput.value.trim();
    if (!text) return;

    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({
            text: text,
            name: currentName,
            phone: currentPhone,
        }));
    }

    if (!textToSend) {
        chatInput.value = "";
    }
}

// -------------------------------------------------------------
// CRM Inspector Live UI Updates
// -------------------------------------------------------------
function updateCRMInspector(lead) {
    if (!lead) return;

    // Attributes
    document.getElementById("lead-id-pill").innerText = lead.lead_id || "lead_new";
    document.getElementById("attr-name").innerText = lead.name || "Client Name Pending";
    document.getElementById("attr-phone").innerText = lead.phone || currentPhone;
    document.getElementById("attr-industry").innerText = lead.industry || "GENERAL_SMB";
    document.getElementById("attr-service").innerText = lead.service_needed || "General Inquiry";
    document.getElementById("attr-budget").innerText = lead.budget_bracket || "Exploring Options";
    document.getElementById("attr-timeline").innerText = lead.timeline || "Pending Details";
    document.getElementById("attr-city").innerText = lead.city || "Not Provided";
    document.getElementById("attr-email").innerText = lead.email || "—";

    // Stage
    const stage = lead.stage || "NEW";
    document.getElementById("stage-text").innerText = stage;
    const stageBadge = document.getElementById("lead-stage-badge");
    
    if (stage === "SLOT_BOOKED") {
        stageBadge.className = "mt-1 inline-flex items-center gap-1.5 bg-emerald-900 text-emerald-300 border border-emerald-500 px-3 py-1 rounded-md text-xs font-bold";
        document.getElementById("booking-text").innerText = lead.conversation_state?.confirmed_slot || "Slot Confirmed 🎉";
    } else if (stage === "QUALIFIED") {
        stageBadge.className = "mt-1 inline-flex items-center gap-1.5 bg-teal-900 text-teal-300 border border-teal-500 px-3 py-1 rounded-md text-xs font-bold";
        document.getElementById("booking-text").innerText = "Ready to Schedule";
    } else {
        stageBadge.className = "mt-1 inline-flex items-center gap-1.5 bg-slate-800 text-slate-300 border border-slate-600 px-3 py-1 rounded-md text-xs font-bold";
        document.getElementById("booking-text").innerText = "Pending Qualification";
    }

    // Lead Score
    const score = lead.lead_score || 15;
    document.getElementById("lead-score-val").innerText = score;
    const scoreRing = document.getElementById("score-ring");
    const scoreLabel = document.getElementById("lead-score-label");

    scoreRing.setAttribute("stroke-dasharray", `${score}, 100`);

    if (score >= 75) {
        scoreRing.setAttribute("class", "text-emerald-400 transition-all duration-700");
        scoreLabel.innerText = "🔥 Hot Prospect";
        scoreLabel.className = "text-xs font-bold text-emerald-400";
    } else if (score >= 45) {
        scoreRing.setAttribute("class", "text-amber-400 transition-all duration-700");
        scoreLabel.innerText = "⚡ Warm Lead";
        scoreLabel.className = "text-xs font-bold text-amber-400";
    } else {
        scoreRing.setAttribute("class", "text-slate-400 transition-all duration-700");
        scoreLabel.innerText = "❄️ Initial Stage";
        scoreLabel.className = "text-xs font-bold text-slate-400";
    }

    // Tags
    const tagsContainer = document.getElementById("lead-tags-container");
    tagsContainer.innerHTML = "";
    const tags = lead.tags || ["Inbound"];
    tags.forEach((tag) => {
        const span = document.createElement("span");
        span.className = "bg-emerald-900/50 text-emerald-300 border border-emerald-600/40 text-[11px] px-2.5 py-0.5 rounded-full";
        span.innerText = tag;
        tagsContainer.appendChild(span);
    });

    // Funnel Progress Calculation
    let pct = 20;
    if (stage === "ENGAGED") pct = 40;
    else if (stage === "QUALIFYING") pct = 60;
    else if (stage === "QUALIFIED") pct = 80;
    else if (stage === "SLOT_BOOKED") pct = 100;

    document.getElementById("funnel-percent").innerText = `${pct}% Complete`;
    document.getElementById("funnel-bar").style.width = `${pct}%`;
}

// -------------------------------------------------------------
// CRM Database Table Operations
// -------------------------------------------------------------
async function refreshCRMTable() {
    try {
        const query = crmSearchInput.value.trim();
        const url = query ? `/api/leads?search=${encodeURIComponent(query)}` : `/api/leads`;
        const res = await fetch(url);
        if (!res.ok) return;

        const leads = await res.json();
        crmTotalCount.innerText = leads.length;
        crmTableBody.innerHTML = "";

        if (leads.length === 0) {
            crmTableBody.innerHTML = `<tr><td colspan="7" class="text-center py-6 text-slate-500">No leads found. Click "Seed Demo Leads" above!</td></tr>`;
            return;
        }

        leads.forEach((l) => {
            const tr = document.createElement("tr");
            tr.className = "hover:bg-slate-700/50 transition";
            
            let badgeClass = "bg-slate-700 text-slate-300";
            if (l.stage === "SLOT_BOOKED") badgeClass = "bg-emerald-900 text-emerald-300 border border-emerald-500";
            else if (l.stage === "QUALIFIED") badgeClass = "bg-teal-900 text-teal-300 border border-teal-500";
            else if (l.stage === "QUALIFYING") badgeClass = "bg-amber-900 text-amber-300 border border-amber-500";

            let scoreColor = l.lead_score >= 75 ? "text-emerald-400" : l.lead_score >= 45 ? "text-amber-400" : "text-slate-400";

            tr.innerHTML = `
                <td class="p-2.5">
                    <div class="font-bold text-white">${l.name || 'Anonymous'}</div>
                    <div class="text-[10px] text-slate-400 font-mono">${l.phone}</div>
                </td>
                <td class="p-2.5 text-[11px]">${l.industry}</td>
                <td class="p-2.5 text-[11px] text-slate-200 max-w-[140px] truncate">${l.service_needed || '—'}</td>
                <td class="p-2.5 text-[11px] font-semibold text-amber-300">${l.budget_bracket || '—'}</td>
                <td class="p-2.5">
                    <span class="text-[10px] px-2 py-0.5 rounded-full font-bold ${badgeClass}">${l.stage}</span>
                </td>
                <td class="p-2.5 font-bold ${scoreColor}">${l.lead_score}</td>
                <td class="p-2.5">
                    <button class="text-xs text-emerald-400 hover:text-emerald-300 underline" onclick="loadLeadToPhone('${l.phone}', '${l.name || ''}')">
                        Chat
                    </button>
                </td>
            `;
            crmTableBody.appendChild(tr);
        });

    } catch (e) {
        console.error("Failed to load CRM leads:", e);
    }
}

function loadLeadToPhone(phone, name) {
    currentPhone = phone;
    currentName = name || "Client";
    
    // Switch to first tab
    switchTab("tab-live-lead");
    initWebSocket();
}

// -------------------------------------------------------------
// Persona Switching
// -------------------------------------------------------------
document.querySelectorAll(".persona-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
        document.querySelectorAll(".persona-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");

        currentPhone = btn.getAttribute("data-phone");
        currentName = btn.getAttribute("data-name");

        initWebSocket();
    });
});

// -------------------------------------------------------------
// Tab Switching
// -------------------------------------------------------------
function switchTab(targetTabId) {
    tabButtons.forEach((b) => {
        if (b.getAttribute("data-tab") === targetTabId) {
            b.classList.add("active", "bg-emerald-600", "text-white");
            b.classList.remove("bg-slate-700/50", "text-slate-300");
        } else {
            b.classList.remove("active", "bg-emerald-600", "text-white");
            b.classList.add("bg-slate-700/50", "text-slate-300");
        }
    });

    tabContents.forEach((c) => {
        if (c.id === targetTabId) {
            c.classList.remove("hidden");
            c.classList.add("block");
        } else {
            c.classList.add("hidden");
            c.classList.remove("block");
        }
    });

    if (targetTabId === "tab-crm-table") {
        refreshCRMTable();
    }
}

tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
        switchTab(btn.getAttribute("data-tab"));
    });
});

// -------------------------------------------------------------
// Reset & Seed Actions
// -------------------------------------------------------------
btnResetChat.addEventListener("click", async () => {
    if (confirm(`Reset session and chat history for ${currentPhone}?`)) {
        await fetch(`/api/reset/${encodeURIComponent(currentPhone)}`, { method: "POST" });
        initWebSocket();
        refreshCRMTable();
    }
});

btnSeedData.addEventListener("click", async () => {
    btnSeedData.disabled = true;
    btnSeedData.innerHTML = `<i data-lucide="loader-2" class="w-4 h-4 animate-spin"></i><span>Seeding...</span>`;
    await fetch("/api/seed-sample", { method: "POST" });
    await refreshCRMTable();
    btnSeedData.disabled = false;
    btnSeedData.innerHTML = `<i data-lucide="check" class="w-4 h-4 text-emerald-400"></i><span>Demo Leads Populated!</span>`;
    setTimeout(() => {
        btnSeedData.innerHTML = `<i data-lucide="database" class="w-4 h-4"></i><span>Seed Demo Leads</span>`;
        lucide.createIcons();
    }, 2000);
});

// Sound Toggle
btnToggleSound.addEventListener("click", () => {
    soundEnabled = !soundEnabled;
    soundIcon.setAttribute("data-lucide", soundEnabled ? "volume-2" : "volume-x");
    lucide.createIcons();
});

// Search & Refresh
btnRefreshCrm.addEventListener("click", refreshCRMTable);
crmSearchInput.addEventListener("input", refreshCRMTable);

// -------------------------------------------------------------
// Meta Webhook Tester
// -------------------------------------------------------------
btnSendWebhook.addEventListener("click", async () => {
    const raw = webhookPayloadArea.value.trim();
    webhookStatus.innerText = "Dispatching POST...";
    webhookResponseBox.classList.remove("hidden");
    webhookResponseBox.innerText = "Sending...";

    try {
        const parsed = JSON.parse(raw);
        const res = await fetch("/webhook/whatsapp", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(parsed),
        });
        const json = await res.json();
        webhookStatus.innerText = `HTTP ${res.status}`;
        webhookResponseBox.innerText = JSON.stringify(json, null, 2);
        refreshCRMTable();
    } catch (e) {
        webhookStatus.innerText = "Error";
        webhookResponseBox.innerText = `Payload Error: ${e.message}`;
    }
});

// -------------------------------------------------------------
// Chat Input Handlers
// -------------------------------------------------------------
btnSend.addEventListener("click", () => sendMessage());
chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
        sendMessage();
    }
});

// -------------------------------------------------------------
// Initialize App
// -------------------------------------------------------------
document.addEventListener("DOMContentLoaded", () => {
    initWebSocket();
    refreshCRMTable();
});
