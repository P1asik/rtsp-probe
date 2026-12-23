const healthBadge = document.getElementById("healthBadge");
const themeButton = document.getElementById("themeButton");
const helpButton = document.getElementById("helpButton");

const addRtspButton = document.getElementById("addRtspButton");
const addAccessButton = document.getElementById("addAccessButton");
const probeButton = document.getElementById("probeButton");
const accessButton = document.getElementById("accessButton");
const clearRtspButton = document.getElementById("clearRtspButton");
const clearAccessButton = document.getElementById("clearAccessButton");
const copyReportButton = document.getElementById("copyReportButton");
const copyAccessReportButton = document.getElementById("copyAccessReportButton");
const exportReportButton = document.getElementById("exportReportButton");
const exportAccessReportButton = document.getElementById("exportAccessReportButton");
const networkButton = document.getElementById("networkButton");

const transportSelect = document.getElementById("transportSelect");
const timeoutInput = document.getElementById("timeoutInput");
const concurrencyInput = document.getElementById("concurrencyInput");
const stabilitySelect = document.getElementById("stabilitySelect");
const portPresetSelect = document.getElementById("portPresetSelect");
const customPortsInput = document.getElementById("customPortsInput");
const apiPathInput = document.getElementById("apiPathInput");
const pingSelect = document.getElementById("pingSelect");
const portProfilePreview = document.getElementById("portProfilePreview");

const rtspQueue = document.getElementById("rtspQueue");
const accessQueue = document.getElementById("accessQueue");
const rtspProgress = document.getElementById("rtspProgress");
const accessProgress = document.getElementById("accessProgress");
const rtspProgressText = document.getElementById("rtspProgressText");
const accessProgressText = document.getElementById("accessProgressText");
const rtspProgressBar = document.getElementById("rtspProgressBar");
const accessProgressBar = document.getElementById("accessProgressBar");

const targetDialog = document.getElementById("targetDialog");
const dialogTitle = document.getElementById("dialogTitle");
const dialogHint = document.getElementById("dialogHint");
const dialogCloseButton = document.getElementById("dialogCloseButton");
const dialogCancelButton = document.getElementById("dialogCancelButton");
const dialogAddButton = document.getElementById("dialogAddButton");
const targetLabelInput = document.getElementById("targetLabelInput");
const targetValueInput = document.getElementById("targetValueInput");
const targetValueLabel = document.getElementById("targetValueLabel");
const helpDialog = document.getElementById("helpDialog");
const helpCloseButton = document.getElementById("helpCloseButton");

let dialogMode = "rtsp";
let rtspTargets = [];
let accessTargets = [];
let lastResults = [];
let lastAccessResults = [];
let feedbackAudioContext = null;

const STATUS_LABELS = {
  idle: "Ждёт",
  loading: "Проверка",
  ok: "OK",
  warn: "Внимание",
  fail: "Не отвечает",
};

const PORT_PROFILES = {
  camera: { title: "Камера", ports: [554, 8554, 80, 443], note: "RTSP + web-интерфейс камеры" },
  panel: {
    title: "Домофонная панель",
    ports: [80, 443, 554, 5060, 8080],
    note: "HTTP/HTTPS, RTSP, SIP",
  },
  api: { title: "API / HTTP", ports: [80, 443, 8080, 8443], note: "web/API доступность" },
  rtsp: { title: "RTSP", ports: [554, 8554, 10554], note: "только потоковые порты" },
  sip: { title: "SIP", ports: [5060, 5061], note: "TCP 5060 и 5061. Без регистрации и звонка" },
  custom: { title: "Только свои", ports: [], note: "проверяются только порты из поля ниже" },
};

document.addEventListener("DOMContentLoaded", () => {
  addRtspButton.addEventListener("click", () => openTargetDialog("rtsp"));
  addAccessButton.addEventListener("click", () => openTargetDialog("access"));
  probeButton.addEventListener("click", runProbe);
  accessButton.addEventListener("click", runAccessCheck);
  clearRtspButton.addEventListener("click", clearRtsp);
  clearAccessButton.addEventListener("click", clearAccess);
  copyReportButton.addEventListener("click", copyFullReport);
  copyAccessReportButton.addEventListener("click", copyAccessFullReport);
  exportReportButton.addEventListener("click", exportFullReport);
  exportAccessReportButton.addEventListener("click", exportAccessFullReport);
  networkButton.addEventListener("click", runNetworkForAll);
  dialogCloseButton.addEventListener("click", closeTargetDialog);
  dialogCancelButton.addEventListener("click", closeTargetDialog);
  dialogAddButton.addEventListener("click", addTargetsFromDialog);
  themeButton.addEventListener("click", toggleTheme);
  helpButton.addEventListener("click", openHelpDialog);
  helpCloseButton.addEventListener("click", closeHelpDialog);
  portPresetSelect.addEventListener("change", updatePortProfilePreview);
  customPortsInput.addEventListener("input", updatePortProfilePreview);

  applyTheme(localStorage.getItem("rtsp-theme") || "light");
  checkHealth();
  updatePortProfilePreview();
  renderAll();
});

async function checkHealth() {
  try {
    const response = await fetch("/api/health");
    const data = await response.json();
    const ready = Boolean(data.ffprobe_available && data.ffmpeg_available);
    healthBadge.textContent = ready ? "Готово к проверке" : "Нужны FFmpeg / ffprobe";
    healthBadge.classList.toggle("bad", !ready);
  } catch (error) {
    healthBadge.textContent = `сервер недоступен: ${error.message}`;
    healthBadge.classList.add("bad");
  }
}

function openTargetDialog(mode) {
  dialogMode = mode;
  targetLabelInput.value = "";
  targetValueInput.value = "";

  if (mode === "rtsp") {
    dialogTitle.textContent = "Добавить RTSP-поток";
    dialogHint.textContent =
      "Вставь RTSP-ссылку. Можно несколько строк, каждая станет отдельной карточкой.";
    targetValueLabel.textContent = "RTSP-ссылка";
    targetValueInput.placeholder = "rtsp://192.0.2.10:554/stream1";
  } else {
    dialogTitle.textContent = "Добавить цель для ping/портов";
    dialogHint.textContent = "Вставь IP, домен или ссылку. Можно несколько строк.";
    targetValueLabel.textContent = "IP / домен / URL";
    targetValueInput.placeholder = "192.0.2.10\n192.0.2.11:554\nrtsp://192.0.2.12:554/stream1";
  }

  targetDialog.showModal();
  window.setTimeout(() => targetValueInput.focus(), 50);
}

function closeTargetDialog() {
  targetDialog.close();
  targetValueInput.value = "";
}

function addTargetsFromDialog() {
  const values = splitInputLines(targetValueInput.value);
  if (!values.length) {
    targetValueInput.focus();
    return;
  }

  if (
    dialogMode === "rtsp" &&
    values.some((v) => !/^rtsp:\/\//i.test(v) || displayEndpoint(v) === "[скрыто]")
  ) {
    dialogHint.textContent = "Проверь адрес. Каждая строка должна начинаться с rtsp://";
    targetValueInput.focus();
    return;
  }
  const baseLabel = targetLabelInput.value.trim();
  const targets = dialogMode === "rtsp" ? rtspTargets : accessTargets;
  for (const [index, value] of values.entries()) {
    const label = baseLabel && values.length > 1 ? `${baseLabel} ${index + 1}` : baseLabel;
    targets.push(createTarget(value, label));
  }

  closeTargetDialog();
  renderAll();
}

function createTarget(value, label = "") {
  return {
    id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
    value: value.trim(),
    label: label || guessLabel(value),
    result: null,
    route: null,
    snapshot: null,
    loading: false,
    routeLoading: false,
    snapshotLoading: false,
    error: "",
  };
}

function splitInputLines(value) {
  return String(value || "")
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line && !line.startsWith("#"));
}

function displayEndpoint(value) {
  try {
    const url = new URL(value.includes("://") ? value : "http://" + value);
    return (value.includes("://") ? url.protocol + "//" : "") + url.host;
  } catch {
    return "[скрыто]";
  }
}

function guessLabel(value) {
  return displayEndpoint(value).split("://").pop();
}

function renderAll() {
  renderQueue("rtsp");
  renderQueue("access");
  copyReportButton.disabled = !lastResults.length;
  copyAccessReportButton.disabled = !accessTargets.some((target) => target.result || target.route);
  exportReportButton.disabled = !lastResults.length;
  exportAccessReportButton.disabled = !accessTargets.some(
    (target) => target.result || target.route,
  );
  networkButton.disabled = !accessTargets.length;
}

function renderQueue(kind) {
  const queue = kind === "rtsp" ? rtspQueue : accessQueue;
  const targets = kind === "rtsp" ? rtspTargets : accessTargets;
  queue.innerHTML = "";

  if (!targets.length) {
    queue.innerHTML =
      kind === "rtsp"
        ? `<div class="empty-state">Пока нет потоков. Нажми “Добавить поток”.</div>`
        : `<div class="empty-state">Пока нет целей. Нажми “Добавить цель”.</div>`;
    return;
  }

  for (const target of targets) {
    queue.appendChild(buildTargetCard(kind, target));
  }
}

function buildTargetCard(kind, target) {
  const status =
    target.loading || target.routeLoading || target.snapshotLoading
      ? "loading"
      : target.result?.status ||
        target.route?.status ||
        target.snapshot?.status ||
        (target.error ? "fail" : "idle");
  const card = document.createElement("article");
  card.className = `target-card ${status}`;
  const actionButtons = [];
  if (target.result || target.route)
    actionButtons.push(
      `<button type="button" class="secondary mini-button copy-target">Скопировать</button>`,
    );
  if (kind === "rtsp") {
    actionButtons.push(
      `<button type="button" class="secondary mini-button vlc-target">VLC</button>`,
    );
    actionButtons.push(
      `<button type="button" class="secondary mini-button snapshot-target">Кадр</button>`,
    );
  }
  if (kind === "access") {
    actionButtons.push(
      `<button type="button" class="secondary mini-button route-target">Маршрут</button>`,
    );
    actionButtons.push(
      `<button type="button" class="secondary mini-button cmd-target">CMD</button>`,
    );
  }
  actionButtons.push(
    `<button type="button" class="secondary mini-button delete-target">Удалить</button>`,
  );

  card.innerHTML = `
    <div class="target-main">
      <div>
        <div class="target-title">
          <span class="status-badge ${status}">${escapeHtml(STATUS_LABELS[status] || status)}</span>
          <h3>${escapeHtml(target.label || "Без названия")}</h3>
        </div>
        <div class="target-value">${escapeHtml(displayEndpoint(target.value))}</div>
      </div>
      <div class="target-actions">
        ${actionButtons.join("")}
      </div>
    </div>
    ${target.loading || target.routeLoading || target.snapshotLoading ? `<div class="card-progress"><div class="loading"></div></div>` : ""}
    ${target.error ? `<div class="result-body"><div class="notice">${escapeHtml(target.error)}</div></div>` : ""}
    ${kind === "rtsp" && target.result ? renderRtspResult(target.result, target) : ""}
    ${kind === "rtsp" && !target.result && target.snapshot ? renderSnapshot(target) : ""}
    ${kind === "access" && (target.result || target.route) ? renderAccessResult(target.result, target) : ""}
  `;

  card
    .querySelector(".delete-target")
    .addEventListener("click", () => deleteTarget(kind, target.id));
  const copyButton = card.querySelector(".copy-target");
  if (copyButton) {
    copyButton.addEventListener("click", () => {
      const text =
        kind === "rtsp" ? buildRtspReport([target.result]) : buildAccessTargetReport([target]);
      copyText(text, copyButton);
    });
  }
  const vlcButton = card.querySelector(".vlc-target");
  if (vlcButton) vlcButton.addEventListener("click", () => openInVlc(target.id, vlcButton));
  const snapshotButton = card.querySelector(".snapshot-target");
  if (snapshotButton) snapshotButton.addEventListener("click", () => takeSnapshot(target.id));
  const cmdButton = card.querySelector(".cmd-target");
  if (cmdButton) cmdButton.addEventListener("click", () => openCmdForTarget(target.id, cmdButton));
  const routeButton = card.querySelector(".route-target");
  if (routeButton) routeButton.addEventListener("click", () => runNetworkForTarget(target.id));
  return card;
}

function renderRtspResult(result, target) {
  const codecStatus = getCodecStatus(result);
  const bitrateStatus = result.bitrate ? "ok" : "warn";
  const videoStatus = result.codec ? "ok" : "fail";
  return `
    <div class="result-body">
      <div class="facts">
        ${factHtml("Кодек", normalizeCodec(result.codec))}
        ${factHtml("Разрешение", result.resolution || "-")}
        ${factHtml("FPS", result.fps || "-")}
        ${factHtml("Bitrate", result.bitrate || "-")}
      </div>
      <div class="visual-grid">
        ${signalHtml(codecStatus, "Кодек", normalizeCodec(result.codec))}
        ${signalHtml(videoStatus, "Видео", result.resolution || "поток не найден")}
        ${signalHtml(bitrateStatus, "Bitrate", result.bitrate || "не отдался")}
      </div>
      ${result.stability ? renderStability(result.stability) : ""}
      ${target.snapshot ? renderSnapshot(target) : ""}
      <div class="summary">${escapeHtml(result.summary || "")}</div>
      <div class="recommendation">${escapeHtml(result.recommendation || "")}</div>
      <details>
        <summary>Технические детали</summary>
        <pre>${escapeHtml(JSON.stringify(result, null, 2))}</pre>
      </details>
    </div>
  `;
}

function renderAccessResult(result, target) {
  const route = target.route;
  const pingStatus = result?.ping?.status || "skip";
  const ports = result?.ports || [];
  const openPorts = result?.open_ports?.length ? result.open_ports.join(", ") : "-";
  const host = result?.host || route?.host || displayEndpoint(target.value);
  return `
    <div class="result-body">
      <div class="facts">
        ${factHtml("Host", host || "-")}
        ${factHtml("Ping", result ? pingText(result.ping) : "-")}
        ${factHtml("Открытые порты", openPorts)}
        ${factHtml("Ответ", result ? formatElapsed(result.elapsed_ms || 0) : "-")}
      </div>
      ${renderPacketFlow(result, route, target)}
      ${
        result
          ? `
        <div class="visual-grid">
          ${signalHtml(pingStatusToClass(pingStatus), "Ping", result.ping?.summary || "не проверялся")}
          ${signalHtml(result.open_ports?.length ? "ok" : "fail", "TCP", result.open_ports?.length ? `открыто: ${openPorts}` : "нет открытых портов")}
          ${signalHtml(result.status, "Итог", statusText(result.status))}
        </div>
        ${renderPing(result.ping)}
        <div class="ports-grid">
          ${ports.map(portHtml).join("")}
        </div>
        <div class="summary">${escapeHtml(result.summary || "")}</div>
        <div class="recommendation">${escapeHtml(result.recommendation || "")}</div>
      `
          : ""
      }
      ${route ? renderRoute(route) : ""}
      <details>
        <summary>Ping, порты, DNS и route</summary>
        <pre>${escapeHtml(JSON.stringify({ access: result, route }, null, 2))}</pre>
      </details>
    </div>
  `;
}

function renderPacketFlow(result, route, target) {
  const host = result?.host || route?.host || displayEndpoint(target.value);
  const pingStatus = result ? pingStatusToClass(result.ping?.status || "skip") : "warn";
  const tcpStatus = result ? (result.open_ports?.length ? "ok" : "fail") : "warn";
  const dnsStatus = route?.dns?.status ? pingStatusToClass(route.dns.status) : "warn";
  const routeStatus = route?.status ? pingStatusToClass(route.status) : "warn";
  const finalStatus = result?.status || route?.status || "warn";
  const localIp = result?.ping?.local_ip || route?.local_ip || "этот ПК";
  const hopCount = route?.trace?.hops?.length || 0;
  const note = packetFlowNote(result, route);
  const nodes = [
    { status: "ok", title: "ПК", text: localIp },
    {
      status: pingStatus,
      title: "ICMP",
      text:
        result?.ping?.status === "skip"
          ? "отключён"
          : result
            ? `${result.ping?.received || 0}/${result.ping?.sent || 0}`
            : "по кнопке проверки",
    },
    {
      status: tcpStatus,
      title: "TCP",
      text: result?.open_ports?.length
        ? `open: ${result.open_ports.join(", ")}`
        : result
          ? "нет открытых"
          : "не проверялся",
    },
    { status: dnsStatus, title: "DNS", text: route?.dns?.summary || "по кнопке Маршрут" },
    { status: routeStatus, title: "Route", text: route ? `${hopCount} hop` : "не строился" },
    { status: finalStatus, title: "Цель", text: host || "-" },
  ];
  return `
    <section class="packet-flow ${escapeHtml(finalStatus)}">
      <div class="subhead">
        <strong>Проверки с этого ПК</strong>
        <span>источник и результаты</span>
      </div>
      <div class="packet-lane">
        ${nodes.map((node, index) => packetNodeHtml(node, index < nodes.length - 1)).join("")}
      </div>
      <div class="flow-note">${escapeHtml(note)}</div>
    </section>
  `;
}

function packetNodeHtml(node, hasNext) {
  return `
    <div class="packet-step ${escapeHtml(node.status)}">
      <div class="packet-node">
        <b>${escapeHtml(node.title)}</b>
        <span>${escapeHtml(node.text || "-")}</span>
      </div>
      ${hasNext ? `<div class="packet-link"><i></i></div>` : ""}
    </div>
  `;
}

function packetFlowNote(result, route) {
  if (!result && !route)
    return "Сначала запусти ping/порты или маршрут, потом здесь появится схема.";
  if (result?.open_ports?.length && result?.ping?.status === "fail") {
    return "TCP-порт открыт, но ping не проходит. Это часто означает, что ICMP запрещён, а не что устройство недоступно.";
  }
  if (result?.ping?.status === "warn") {
    return "Ping нестабильный. Сравни результаты с проверкой TCP и маршрута.";
  }
  if (route?.status === "warn") {
    return "Маршрут виден частично. Traceroute может фильтроваться, поэтому сравни с TCP-портами.";
  }
  if (result?.status === "ok") return "Устройство ответило хотя бы на одну проверку.";
  if (result?.status === "fail")
    return "С этого ПК цель не отвечает по выбранным проверкам. Проверь VPN, сеть, адрес и firewall.";
  return "Схема показывает только проверки, которые уже запускались в этой карточке.";
}

function renderPing(ping) {
  if (!ping || ping.status === "skip") return "";
  const stages = ping.stages || [];
  const source = ping.local_ip
    ? `с этого ПК, локальный IP: ${ping.local_ip}`
    : ping.source || "с этого ПК";
  const avg = ping.avg_ms == null ? "-" : `${ping.avg_ms} мс`;
  return `
    <section class="ping-box ${escapeHtml(pingStatusToClass(ping.status))}">
      <div class="subhead">
        <strong>Двухэтапный ping</strong>
        <span>${escapeHtml(source)}</span>
      </div>
      <div class="ping-total">
        ${factHtml("Ответы", `${ping.received || 0}/${ping.sent || 0}`)}
        ${factHtml("Потери", `${ping.loss_percent ?? "-"}%`)}
        ${factHtml("Среднее", avg)}
      </div>
      <div class="ping-summary">${escapeHtml(ping.summary || "")}</div>
      <div class="ping-stages">
        ${stages.map(pingStageHtml).join("")}
      </div>
    </section>
  `;
}

function pingStageHtml(stage) {
  const attempts = stage.attempts || [];
  const avg = stage.avg_ms == null ? "-" : `${stage.avg_ms} мс`;
  return `
    <div class="ping-stage ${escapeHtml(pingStatusToClass(stage.status))}">
      <div class="ping-stage-head">
        <strong>${escapeHtml(stage.stage)}. ${escapeHtml(stage.name || "Замер")}</strong>
        <span>${escapeHtml(`${stage.received}/${stage.sent} ответов · потери ${stage.loss_percent}% · avg ${avg}`)}</span>
      </div>
      <div class="ping-attempts">
        ${attempts.map(pingAttemptHtml).join("")}
      </div>
    </div>
  `;
}

function pingAttemptHtml(attempt) {
  const status = pingStatusToClass(attempt.status);
  const text = attempt.rtt_ms == null ? "нет" : `${attempt.rtt_ms} мс`;
  const title = [
    attempt.summary,
    attempt.address,
    attempt.ttl ? `TTL ${attempt.ttl}` : "",
    attempt.raw,
  ]
    .filter(Boolean)
    .join(" · ");
  return `
    <div class="ping-attempt ${escapeHtml(status)}" title="${escapeHtml(title)}">
      <b>${escapeHtml(String(attempt.index))}</b>
      <span>${escapeHtml(text)}</span>
    </div>
  `;
}

function renderStability(stability) {
  const items = stability.items || [];
  return `
    <section class="stability-box">
      <div class="subhead">
        <strong>Стабильность</strong>
        <span>${stability.availability}% · OK ${stability.ok}, внимание ${stability.warn}, fail ${stability.fail}</span>
      </div>
      <div class="stability-strip">
        ${items.map((item) => `<span class="${escapeHtml(item.status)}" title="${escapeHtml(item.summary || "")}">${item.index}</span>`).join("")}
      </div>
    </section>
  `;
}

function renderSnapshot(target) {
  if (!target.snapshot) return "";
  const snap = target.snapshot;
  if (snap.status !== "ok") {
    return `<div class="notice">${escapeHtml(snap.summary || "Кадр не получен.")}</div>`;
  }
  return `
    <section class="snapshot-box">
      <div class="subhead">
        <strong>Снимок кадра</strong>
        <span>${escapeHtml(formatElapsed(snap.elapsed_ms || 0))}</span>
      </div>
      <img src="${snap.image}" alt="Снимок RTSP-потока">
    </section>
  `;
}

function renderRoute(route) {
  const hops = route.trace?.hops || [];
  return `
    <section class="route-box">
      <div class="subhead">
        <strong>DNS / route / traceroute</strong>
        <span>${escapeHtml(route.summary || "")}</span>
      </div>
      <div class="route-facts">
        ${factHtml("DNS", route.dns?.summary || "-")}
        ${factHtml("Локальный IP", route.local_ip || "-")}
        ${factHtml("Хопов", hops.length || "-")}
      </div>
      <div class="route-path">
        ${hops.map(routeHopHtml).join("") || `<div class="notice">Хопы не найдены.</div>`}
      </div>
      <div class="recommendation">${escapeHtml(route.recommendation || "")}</div>
    </section>
  `;
}

function routeHopHtml(hop) {
  const status = hop.timeout ? "fail" : hop.address ? "ok" : "warn";
  const rtt = hop.rtt_ms == null ? "" : `${hop.rtt_ms} мс`;
  return `
    <div class="route-hop ${status}">
      <b>${escapeHtml(String(hop.hop))}</b>
      <span>${escapeHtml(hop.address || "*")}</span>
      <em>${escapeHtml(rtt)}</em>
    </div>
  `;
}

function factHtml(label, value) {
  return `<div class="fact"><span>${escapeHtml(label)}</span><b>${escapeHtml(String(value))}</b></div>`;
}

function signalHtml(status, title, text) {
  return `<div class="signal-card ${escapeHtml(status)}"><strong>${escapeHtml(title)}</strong><span>${escapeHtml(text || "-")}</span></div>`;
}

function portHtml(item) {
  const status = item.status === "open" ? "open" : item.status === "warn" ? "warn" : "closed";
  const extra = item.http?.summary ? ` · ${item.http.summary}` : "";
  return `
    <div class="port-chip ${status}">
      <b>${escapeHtml(String(item.port))}</b>
      <span>${escapeHtml(portText(item.status))}</span>
      <span>${escapeHtml((item.summary || "") + extra)}</span>
    </div>
  `;
}

function getCodecStatus(result) {
  const codec = String(result.codec || "").toLowerCase();
  if (codec === "h264") return "ok";
  if (codec === "hevc" || codec === "h265") return "warn";
  if (!codec || codec === "unknown") return "fail";
  return "warn";
}

async function runProbe() {
  armFeedbackAudio();
  if (!rtspTargets.length) {
    rtspQueue.innerHTML = `<div class="notice">Добавь хотя бы один RTSP-поток.</div>`;
    return;
  }

  setRunLoading("rtsp", true);
  lastResults = [];
  rtspTargets = rtspTargets.map((target) => ({
    ...target,
    result: null,
    error: "",
    loading: false,
  }));
  renderAll();

  for (const [index, target] of rtspTargets.entries()) {
    const samples = Number(stabilitySelect.value || 1);
    updateProgress(
      "rtsp",
      index,
      rtspTargets.length,
      samples > 1 ? `Стабильность: ${target.label}` : `Проверяю: ${target.label}`,
    );
    target.loading = true;
    renderQueue("rtsp");
    try {
      const response = await fetch(samples > 1 ? "/api/stability" : "/api/probe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          urls: target.value,
          transport: transportSelect.value,
          timeout: timeoutInput.value,
          concurrency: 1,
          samples,
          interval: samples > 1 ? 2 : 0,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        target.error = data.error || "Проверка не выполнена.";
      } else {
        target.result = (data.results || [])[0] || null;
        if (target.result) lastResults.push(target.result);
      }
    } catch (error) {
      target.error = `Ошибка запроса: ${error.message}`;
    } finally {
      target.loading = false;
      updateProgress("rtsp", index + 1, rtspTargets.length, `Готово: ${target.label}`);
      renderAll();
    }
  }

  setRunLoading("rtsp", false);
  notifyRunComplete(rtspTargets);
}

async function runAccessCheck() {
  armFeedbackAudio();
  if (!accessTargets.length) {
    accessQueue.innerHTML = `<div class="notice">Добавь IP, домен или ссылку.</div>`;
    return;
  }

  setRunLoading("access", true);
  lastAccessResults = [];
  accessTargets = accessTargets.map((target) => ({
    ...target,
    result: null,
    error: "",
    loading: false,
  }));
  renderAll();

  for (const [index, target] of accessTargets.entries()) {
    updateProgress("access", index, accessTargets.length, `Ping/порты: ${target.label}`);
    target.loading = true;
    renderQueue("access");
    try {
      const response = await fetch("/api/access", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          targets: target.value,
          preset: portPresetSelect.value,
          ports: customPortsInput.value,
          api_path: apiPathInput.value || "/",
          ping: pingSelect.value === "yes",
          timeout: timeoutInput.value,
          concurrency: 1,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        target.error = data.error || "Проверка доступности не выполнена.";
      } else {
        target.result = (data.results || [])[0] || null;
        if (target.result) lastAccessResults.push(target.result);
      }
    } catch (error) {
      target.error = `Ошибка запроса: ${error.message}`;
    } finally {
      target.loading = false;
      updateProgress("access", index + 1, accessTargets.length, `Готово: ${target.label}`);
      renderAll();
    }
  }

  setRunLoading("access", false);
  notifyRunComplete(accessTargets);
}

function armFeedbackAudio() {
  try {
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (!AudioContext) return;
    feedbackAudioContext ||= new AudioContext();
    if (feedbackAudioContext.state === "suspended") feedbackAudioContext.resume();
  } catch (_) {
    feedbackAudioContext = null;
  }
}

function notifyRunComplete(targets) {
  const hasFail = targets.some((target) => target.error || target.result?.status === "fail");
  const hasWarn = targets.some((target) => target.result?.status === "warn");
  const status = hasFail ? "fail" : hasWarn ? "warn" : "ok";
  playFeedback(status);
  document.body.classList.remove("ui-flash-ok", "ui-flash-warn", "ui-flash-fail");
  void document.body.offsetWidth;
  document.body.classList.add(`ui-flash-${status}`);
  window.setTimeout(() => document.body.classList.remove(`ui-flash-${status}`), 900);
}

function playFeedback(status) {
  if (!feedbackAudioContext) return;
  const frequencies = status === "ok" ? [620, 820] : status === "warn" ? [520, 430] : [260, 190];
  frequencies.forEach((frequency, index) => {
    const oscillator = feedbackAudioContext.createOscillator();
    const gain = feedbackAudioContext.createGain();
    const start = feedbackAudioContext.currentTime + index * 0.11;
    oscillator.frequency.value = frequency;
    oscillator.type = "sine";
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(0.055, start + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.1);
    oscillator.connect(gain);
    gain.connect(feedbackAudioContext.destination);
    oscillator.start(start);
    oscillator.stop(start + 0.11);
  });
}

function setRunLoading(kind, isLoading) {
  if (kind === "rtsp") {
    probeButton.disabled = isLoading;
    addRtspButton.disabled = isLoading;
    probeButton.textContent = isLoading ? "Проверяю..." : "Проверить RTSP";
    rtspProgress.hidden = !isLoading && !lastResults.length;
  } else {
    accessButton.disabled = isLoading;
    addAccessButton.disabled = isLoading;
    accessButton.textContent = isLoading ? "Проверяю..." : "Проверить доступность";
    accessProgress.hidden = !isLoading && !lastAccessResults.length;
  }
}

function updateProgress(kind, done, total, label) {
  const percent = total ? Math.round((done / total) * 100) : 0;
  const text = `${percent}% · ${label}`;
  if (kind === "rtsp") {
    rtspProgress.hidden = false;
    rtspProgressText.textContent = text;
    rtspProgressBar.style.width = `${percent}%`;
  } else {
    accessProgress.hidden = false;
    accessProgressText.textContent = text;
    accessProgressBar.style.width = `${percent}%`;
  }
}

function deleteTarget(kind, id) {
  if (kind === "rtsp") {
    rtspTargets = rtspTargets.filter((target) => target.id !== id);
    lastResults = rtspTargets.map((target) => target.result).filter(Boolean);
  } else {
    accessTargets = accessTargets.filter((target) => target.id !== id);
    lastAccessResults = accessTargets.map((target) => target.result).filter(Boolean);
  }
  renderAll();
}

function clearRtsp() {
  rtspTargets = [];
  lastResults = [];
  rtspProgress.hidden = true;
  rtspProgressBar.style.width = "0%";
  renderAll();
}

function clearAccess() {
  accessTargets = [];
  lastAccessResults = [];
  accessProgress.hidden = true;
  accessProgressBar.style.width = "0%";
  renderAll();
}

async function readJsonResponse(response, actionName) {
  const text = await response.text();
  try {
    return JSON.parse(text);
  } catch (_) {
    throw new Error(
      `${actionName}: backend вернул нечитаемый ответ (${response.status}). Перезапусти программу.`,
    );
  }
}

async function openInVlc(targetId, button) {
  const target = rtspTargets.find((item) => item.id === targetId);
  if (!target) return;
  const original = button.textContent;
  button.disabled = true;
  button.textContent = "Открываю...";
  target.error = "";
  try {
    const response = await fetch("/api/open-vlc", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: target.value }),
    });
    const data = await readJsonResponse(response, "VLC");
    if (!response.ok) {
      target.error = data.error || "VLC не открылся.";
      renderAll();
      return;
    }
    button.textContent = "Открыто";
  } catch (error) {
    target.error = `Ошибка открытия VLC: ${error.message}`;
    renderAll();
  } finally {
    window.setTimeout(() => {
      button.disabled = false;
      button.textContent = original;
    }, 1200);
  }
}

async function openCmdForTarget(targetId, button) {
  const target = accessTargets.find((item) => item.id === targetId);
  if (!target) return;
  const original = button.textContent;
  button.disabled = true;
  button.textContent = "Открываю...";
  target.error = "";
  try {
    const response = await fetch("/api/open-cmd", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target: target.value,
        preset: portPresetSelect.value,
        ports: customPortsInput.value,
        timeout: timeoutInput.value,
      }),
    });
    const data = await readJsonResponse(response, "CMD");
    if (!response.ok) {
      target.error = data.error || "CMD не открылся.";
      renderAll();
      return;
    }
    button.textContent = "Открыто";
  } catch (error) {
    target.error = `Ошибка открытия CMD: ${error.message}`;
    renderAll();
  } finally {
    window.setTimeout(() => {
      button.disabled = false;
      button.textContent = original;
    }, 1200);
  }
}

async function takeSnapshot(targetId) {
  const target = rtspTargets.find((item) => item.id === targetId);
  if (!target) return;
  target.snapshotLoading = true;
  target.error = "";
  renderQueue("rtsp");
  try {
    const response = await fetch("/api/snapshot", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: target.value,
        transport: transportSelect.value,
        timeout: timeoutInput.value,
      }),
    });
    const data = await response.json();
    target.snapshot = data;
    if (!response.ok) target.error = data.error || data.summary || "Снимок не получен.";
  } catch (error) {
    target.snapshot = { status: "fail", summary: `Ошибка снимка: ${error.message}` };
  } finally {
    target.snapshotLoading = false;
    renderAll();
  }
}

async function runNetworkForAll() {
  if (!accessTargets.length) return;
  setRunLoading("access", true);
  for (const [index, target] of accessTargets.entries()) {
    updateProgress("access", index, accessTargets.length, `Маршрут/DNS: ${target.label}`);
    await runNetworkForTarget(target.id, false);
    updateProgress("access", index + 1, accessTargets.length, `Готово: ${target.label}`);
  }
  setRunLoading("access", false);
}

async function runNetworkForTarget(targetId, renderAfter = true) {
  const target = accessTargets.find((item) => item.id === targetId);
  if (!target) return;
  target.routeLoading = true;
  target.error = "";
  if (renderAfter) renderQueue("access");
  try {
    const response = await fetch("/api/network", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        targets: target.value,
        timeout: timeoutInput.value,
        max_hops: 15,
      }),
    });
    const data = await response.json();
    if (!response.ok) {
      target.error = data.error || "Маршрут не проверен.";
    } else {
      target.route = (data.results || [])[0] || null;
    }
  } catch (error) {
    target.error = `Ошибка маршрут и DNS: ${error.message}`;
  } finally {
    target.routeLoading = false;
    renderAll();
  }
}

function updatePortProfilePreview() {
  const profile = PORT_PROFILES[portPresetSelect.value] || PORT_PROFILES.camera;
  const customPorts = splitPorts(customPortsInput.value);
  const ports = [...new Set([...profile.ports, ...customPorts])].sort((a, b) => a - b);
  const portText = ports.length ? ports.join(", ") : "только порты из поля";
  portProfilePreview.innerHTML = `
    <div>
      <strong>${escapeHtml(profile.title)}</strong>
      <span>${escapeHtml(profile.note)}</span>
    </div>
    <code>${escapeHtml(portText)}</code>
  `;
}

function splitPorts(value) {
  return String(value || "")
    .split(/[\s,;]+/)
    .map((item) => Number(item))
    .filter((item) => Number.isInteger(item) && item > 0 && item <= 65535);
}

function exportFullReport() {
  if (!lastResults.length) return;
  downloadText(`rtsp-report-${timestampForFile()}.txt`, buildRtspReport(lastResults));
}

function exportAccessFullReport() {
  const targets = accessTargets.filter((target) => target.result || target.route);
  if (!targets.length) return;
  downloadText(`access-report-${timestampForFile()}.txt`, buildAccessTargetReport(targets));
}

function downloadText(filename, text) {
  const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function timestampForFile() {
  return new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
}

function toggleTheme() {
  const current = document.body.classList.contains("theme-light") ? "light" : "dark";
  applyTheme(current === "light" ? "dark" : "light");
}

function applyTheme(theme) {
  document.body.classList.toggle("theme-light", theme === "light");
  themeButton.textContent = theme === "light" ? "Тёмная тема" : "Светлая тема";
  localStorage.setItem("rtsp-theme", theme);
}

function openHelpDialog() {
  helpDialog.showModal();
}

function closeHelpDialog() {
  helpDialog.close();
}

function normalizeCodec(codec) {
  if (!codec) return "-";
  if (codec === "hevc") return "H.265 / HEVC";
  if (codec === "h264") return "H.264";
  return codec;
}

function pingText(ping) {
  if (!ping) return "-";
  if (ping.status === "ok") return `устойчиво (${ping.received || 0}/${ping.sent || 0})`;
  if (ping.status === "warn") return `нестабильно (${ping.received || 0}/${ping.sent || 0})`;
  if (ping.status === "skip") return "отключён";
  return "не проходит";
}

function pingStatusToClass(status) {
  if (status === "ok") return "ok";
  if (status === "warn") return "warn";
  if (status === "skip") return "warn";
  return "fail";
}

function formatElapsed(ms) {
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)} сек`;
  return `${ms} мс`;
}

function statusText(status) {
  if (status === "ok") return "OK";
  if (status === "warn") return "Нужно проверить";
  return "Не отвечает";
}

function portText(status) {
  if (status === "open") return "открыт";
  if (status === "warn") return "открыт с замечанием";
  return "закрыт";
}

function buildRtspReport(results) {
  const header = results.length === 1 ? "Проверка RTSP" : `Потоков RTSP: ${results.length} шт.`;
  const blocks = results.map((result) => {
    const lines = [
      `Статус: ${statusText(result.status)}`,
      `RTSP: ${result.url}`,
      result.codec
        ? `Видео: ${normalizeCodec(result.codec)}${result.resolution ? `, ${result.resolution}` : ""}${result.fps ? `, ${result.fps} fps` : ""}`
        : "",
      result.bitrate ? `Bitrate: ${result.bitrate}` : "",
      result.audio ? `Аудио: ${result.audio}` : "",
      result.elapsed_ms ? `Время ответа: ${formatElapsed(result.elapsed_ms)}` : "",
      result.stability
        ? `Стабильность: ${result.stability.availability}% (${result.stability.ok} OK / ${result.stability.warn} внимание / ${result.stability.fail} fail)`
        : "",
      "",
      `Вывод: ${result.summary || "-"}`,
      `Что сделать: ${result.recommendation || "-"}`,
      result.error ? `Ошибка ffprobe: ${result.error}` : "",
    ];
    return lines.filter((line) => line !== "").join("\n");
  });
  return `${header}\n\n${blocks.join("\n\n---\n\n")}`;
}

function buildAccessReport(results) {
  const header =
    results.length === 1 ? "Доступность устройства" : `Проверено устройств: ${results.length} шт.`;
  const blocks = results.map((result) => {
    const portsLine = (result.ports || []).map((item) => {
      const http = item.http?.summary ? `; ${item.http.summary}` : "";
      return `- ${item.port}: ${portText(item.status)} (${item.summary}${http})`;
    });
    const checkedPorts = (result.ports || []).map((item) => item.port).join(", ") || "-";
    const lines = [
      `Статус: ${statusText(result.status)}`,
      `Цель: ${result.source || result.host}`,
      `Host: ${result.host}`,
      ...pingReportLines(result.ping),
      `Проверенные порты: ${checkedPorts}`,
      "Порты:",
      ...portsLine,
      "",
      `Вывод: ${result.summary || "-"}`,
      `Что сделать: ${result.recommendation || "-"}`,
    ];
    return lines.filter((line) => line !== "").join("\n");
  });
  return `${header}\n\n${blocks.join("\n\n---\n\n")}`;
}

function pingReportLines(ping) {
  if (!ping) return ["Ping: -"];
  if (ping.status === "skip") return ["Ping: отключён"];
  const lines = [
    `Ping: ${ping.summary || "-"}`,
    `Ping выполнялся: ${ping.source || "локально с этого ПК"}`,
  ];
  for (const stage of ping.stages || []) {
    const avg = stage.avg_ms == null ? "-" : `${stage.avg_ms} мс`;
    const attempts = (stage.attempts || [])
      .map((attempt) =>
        attempt.rtt_ms == null
          ? `${attempt.index}: нет ответа`
          : `${attempt.index}: ${attempt.rtt_ms} мс`,
      )
      .join("; ");
    lines.push(
      `- ${stage.name}: ${stage.received}/${stage.sent}, потери ${stage.loss_percent}%, avg ${avg}`,
    );
    if (attempts) lines.push(`  Ответы: ${attempts}`);
  }
  return lines;
}

function buildAccessTargetReport(targets) {
  const header =
    targets.length === 1 ? "Диагностика устройства" : `Проверено устройств: ${targets.length} шт.`;
  const blocks = targets.map((target) => {
    const result = target.result;
    const route = target.route;
    const chunks = [];
    if (result) chunks.push(buildAccessReport([result]));
    if (route) {
      const hops = route.trace?.hops || [];
      const hopLines = hops.map((hop) => {
        const rtt = hop.rtt_ms == null ? "" : `, ${hop.rtt_ms} мс`;
        return `- ${hop.hop}: ${hop.address || "*"}${rtt}`;
      });
      chunks.push(
        [
          "Route/DNS:",
          `Цель: ${route.source || route.host}`,
          `DNS: ${route.dns?.summary || "-"}`,
          `Локальный IP: ${route.local_ip || "-"}`,
          `Хопов: ${hops.length}`,
          "Маршрут:",
          ...hopLines,
          "",
          `Вывод: ${route.summary || "-"}`,
          `Что сделать: ${route.recommendation || "-"}`,
        ].join("\n"),
      );
    }
    return chunks.join("\n\n");
  });
  return `${header}\n\n${blocks.join("\n\n---\n\n")}`;
}

async function copyFullReport() {
  if (!lastResults.length) return;
  await copyText(buildRtspReport(lastResults), copyReportButton);
}

async function copyAccessFullReport() {
  const targets = accessTargets.filter((target) => target.result || target.route);
  if (!targets.length) return;
  await copyText(buildAccessTargetReport(targets), copyAccessReportButton);
}

async function copyText(text, button) {
  const original = button.textContent;
  await navigator.clipboard.writeText(text);
  button.textContent = "Скопировано";
  window.setTimeout(() => {
    button.textContent = original;
  }, 1100);
}

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
