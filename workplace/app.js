function tone(text) {
  const tones = {
    "открыт": "hold",
    "приостановка": "hold",
    "challenge": "hold",
    "запрос сведений": "hold",
    "проект": "hold",
    "пропуск": "ok",
    "frictionless": "ok",
    "ложное срабатывание": "ok",
    "действует": "ok",
    "архив": "muted",
    "успех": "ok",
    "отклонение": "stop",
    "отказ": "stop",
    "подтверждённое мошенничество": "stop",
    "заблокирована": "stop",
    "отклонено": "muted",
    "отключена": "muted",
  };
  return tones[text] || "neutral";
}

function badge(text) {
  if (!text) return "нет";
  return `<span class="badge" data-tone="${tone(text)}">${esc(text)}</span>`;
}

const PAGES = {
  оператор: [
    ["queue", "Очередь"],
    ["card", "Карточка операции"],
  ],
  аналитик: [
    ["queue", "Очередь"],
    ["card", "Карточка операции"],
    ["rules", "Правила"],
    ["model", "Модель"],
  ],
  руководитель: [
    ["queue", "Очередь"],
    ["card", "Карточка операции"],
    ["rules", "Правила"],
    ["model", "Модель"],
    ["report", "Отчёт"],
    ["threshold", "Порог"],
  ],
  администратор: [
    ["staff", "Сотрудники"],
    ["dictionaries", "Справочники"],
    ["audit", "Журнал"],
  ],
};

let user = null;
let selected = null;

const loginView = document.querySelector("#login-view");
const appView = document.querySelector("#app-view");
const message = document.querySelector("#message");

function showMessage(text, isError) {
  message.textContent = text || "";
  message.classList.toggle("hidden", !text);
  message.classList.toggle("error", Boolean(isError));
}

function empty(value) {
  const text = String(value ?? "").trim();
  return text ? text : null;
}

async function loadDictionaries() {
  const data = await gql(`{
    dictionaries { channels { code name } countries { code name } categories { code name } }
  }`);
  for (const select of document.querySelectorAll("select[name=channelCode]")) {
    const current = select.value;
    select.innerHTML = `<option value="">все</option>` + data.dictionaries.channels
      .map((item) => `<option value="${esc(item.code)}">${esc(item.name)}</option>`)
      .join("");
    select.value = current;
  }
  return data.dictionaries;
}

function showPage(name) {
  document.querySelectorAll("main section").forEach((section) => {
    section.classList.toggle("hidden", section.id !== `page-${name}`);
  });
  document.querySelectorAll("#nav button").forEach((button) => {
    button.classList.toggle("active", button.dataset.page === name);
  });
  showMessage("");
  const jobs = {
    queue: loadQueue,
    rules: loadRules,
    model: loadModels,
    report: loadReport,
    threshold: loadThreshold,
    staff: loadStaff,
    dictionaries: loadDictionaryAdmin,
    audit: loadAudit,
  };
  if (jobs[name]) jobs[name]().catch((error) => showMessage(error.message, true));
}

function enter(session) {
  user = session.user;
  sessionStorage.setItem("monitoring-session", JSON.stringify(session));
  loginView.classList.add("hidden");
  appView.classList.remove("hidden");
  document.querySelector("#who").textContent = user.fullName;
  document.querySelector("#role").textContent = user.role;
  const nav = document.querySelector("#nav");
  nav.innerHTML = "";
  for (const [page, title] of PAGES[user.role]) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = title;
    button.dataset.page = page;
    button.addEventListener("click", () => showPage(page));
    nav.append(button);
  }
  document.querySelector("#draft-form").classList.toggle("hidden", user.role !== "аналитик");
  loadDictionaries().then(() => showPage(PAGES[user.role][0][0])).catch((error) => showMessage(error.message, true));
}

document.querySelector("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = document.querySelector("#login-error");
  error.classList.add("hidden");
  const form = new FormData(event.target);
  try {
    const data = await gql(
      `mutation ($userLogin: String!, $password: String!) {
        login(userLogin: $userLogin, password: $password) {
          token
          user { id login role status fullName }
        }
      }`,
      { userLogin: form.get("login"), password: form.get("password") },
    );
    enter(data.login);
  } catch (reason) {
    error.textContent = reason.message;
    error.classList.remove("hidden");
  }
});

document.querySelector("#logout").addEventListener("click", async () => {
  try {
    await gql("mutation { logout { message } }");
  } catch (error) {
    // сессия уже могла истечь
  }
  sessionStorage.removeItem("monitoring-session");
  location.href = "/";
});

document.querySelector("#queue-filter").addEventListener("submit", (event) => {
  event.preventDefault();
  loadQueue();
});

async function loadQueue() {
  const form = new FormData(document.querySelector("#queue-filter"));
  const data = await gql(
    `query ($status: String, $channelCode: String, $minAmount: String, $maxAmount: String, $sortBy: String!, $descending: Boolean!, $search: String) {
      incidentQueue(status: $status, channelCode: $channelCode, minAmount: $minAmount, maxAmount: $maxAmount, sortBy: $sortBy, descending: $descending, search: $search) {
        id status detectedAt amount currency channelName recipient score recommendation maskedPan operationId
      }
    }`,
    {
      status: empty(form.get("status")),
      channelCode: empty(form.get("channelCode")),
      minAmount: empty(form.get("minAmount")),
      maxAmount: empty(form.get("maxAmount")),
      sortBy: form.get("sortBy"),
      descending: form.get("descending") === "true",
      search: empty(form.get("search")),
    },
  );
  const rows = data.incidentQueue.map((item) => `
    <tr data-id="${item.id}" data-operation="${item.operationId ?? ""}" data-status="${esc(item.status)}">
      <td>${item.id}</td>
      <td>${esc(String(item.detectedAt).replace("T", " "))}</td>
      <td>${esc(item.channelName)}</td>
      <td>${esc(item.amount)} ${esc(item.currency)}</td>
      <td>${esc(item.recipient)}</td>
      <td>${esc(item.maskedPan)}</td>
      <td><span class="score">${item.score}</span></td>
      <td>${badge(item.recommendation)}</td>
      <td>${badge(item.status)}</td>
    </tr>`).join("");
  document.querySelector("#queue-table").innerHTML = `
    <table>
      <thead><tr><th>Инцидент</th><th>Выявлен</th><th>Канал</th><th>Сумма</th><th>Получатель</th><th>Карточка</th><th>Показатель</th><th>Рекомендация</th><th>Статус</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="9">Инцидентов нет</td></tr>`}</tbody>
    </table>`;
  document.querySelector("#queue-action").classList.add("hidden");
  document.querySelectorAll("#queue-table tbody tr[data-id]").forEach((row) => {
    row.addEventListener("click", () => selectIncident(row));
  });
}

function selectIncident(row) {
  selected = {
    id: Number(row.dataset.id),
    operationId: row.dataset.operation ? Number(row.dataset.operation) : null,
    status: row.dataset.status,
  };
  document.querySelectorAll("#queue-table tbody tr").forEach((item) => item.classList.toggle("selected", item === row));
  const action = document.querySelector("#queue-action");
  const analyst = user.role === "аналитик";
  const operator = user.role === "оператор";
  const decides = analyst || operator;
  action.classList.toggle("hidden", !decides && user.role !== "руководитель");
  document.querySelector("#action-title").textContent = `Инцидент ${selected.id}`;
  document.querySelector("#outcome-field").classList.toggle("hidden", !analyst);
  document.querySelector("#comment-field").classList.toggle("hidden", !decides);
  document.querySelector("#release-button").classList.toggle("hidden", !operator);
  document.querySelector("#review-button").classList.toggle("hidden", !analyst);
  document.querySelector("#block-button").classList.toggle("hidden", !(analyst && selected.status === "подтверждённое мошенничество"));
  document.querySelector("#open-card").classList.toggle("hidden", !selected.operationId);
}

document.querySelector("#queue-action").addEventListener("submit", async (event) => {
  event.preventDefault();
  const comment = new FormData(event.target).get("comment");
  try {
    await gql(
      `mutation ($incidentId: Int!, $comment: String!) {
        releaseSuspension(incidentId: $incidentId, comment: $comment) { status }
      }`,
      { incidentId: selected.id, comment },
    );
    showMessage("Приостановка снята как ложное срабатывание");
    loadQueue();
  } catch (error) {
    showMessage(error.message, true);
  }
});

document.querySelector("#review-button").addEventListener("click", async () => {
  const form = new FormData(document.querySelector("#queue-action"));
  try {
    await gql(
      `mutation ($incidentId: Int!, $outcome: String!, $comment: String!) {
        reviewIncident(incidentId: $incidentId, outcome: $outcome, comment: $comment) { status }
      }`,
      { incidentId: selected.id, outcome: form.get("outcome"), comment: form.get("comment") },
    );
    showMessage("Решение записано");
    loadQueue();
  } catch (error) {
    showMessage(error.message, true);
  }
});

document.querySelector("#block-button").addEventListener("click", async () => {
  try {
    const data = await gql(
      `mutation ($incidentId: Int!) {
        blockCard(incidentId: $incidentId) { message }
      }`,
      { incidentId: selected.id },
    );
    showMessage(data.blockCard.message);
    loadQueue();
  } catch (error) {
    showMessage(error.message, true);
  }
});

document.querySelector("#open-card").addEventListener("click", () => {
  document.querySelector("#card-form [name=id]").value = selected.operationId;
  showPage("card");
  document.querySelector("#card-form").requestSubmit();
});

document.querySelector("#card-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = Number(new FormData(event.target).get("id"));
  try {
    const data = await gql(
      `query ($id: Int!) {
        operationCard(id: $id) {
          id amount currency createdAt recipient limitChecked channelName countryName categoryName
          maskedPan cardStatus paymentSystem holderName clientName authMode authResult score scoreSource recommendation
          firedRules { condition weight state }
          decisions { outcome comment createdAt authorName authorRole }
          blocks { reason blockedAt authorName authorRole }
          history { amount currency createdAt channelName recipient }
        }
      }`,
      { id },
    );
    renderCard(data.operationCard);
    showMessage("");
  } catch (error) {
    document.querySelector("#card-body").innerHTML = "";
    showMessage(error.message, true);
  }
});

function renderCard(card) {
  const rules = card.firedRules.length
    ? card.firedRules.map((rule) => `${esc(rule.condition)} (${rule.weight}, ${esc(rule.state)})`).join("<br>")
    : "нет";
  const decisions = card.decisions.length
    ? card.decisions.map((item) => `${esc(item.createdAt)} — ${esc(item.outcome)}, ${esc(item.authorName)}, ${esc(item.authorRole)}. ${esc(item.comment)}`).join("<br>")
    : "нет";
  const blocks = card.blocks.length
    ? card.blocks.map((item) => `${esc(item.blockedAt)} — ${esc(item.reason)}, ${esc(item.authorName)}`).join("<br>")
    : "нет";
  const history = card.history.length
    ? card.history.map((item) => `${esc(item.createdAt)} ${esc(item.amount)} ${esc(item.currency)}, ${esc(item.channelName)}, ${esc(item.recipient)}`).join("<br>")
    : "нет";
  document.querySelector("#card-body").innerHTML = `
    <dl>
      <dt>Операция</dt><dd>${card.id}</dd>
      <dt>Сумма</dt><dd>${esc(card.amount)} ${esc(card.currency)}</dd>
      <dt>Время</dt><dd>${esc(card.createdAt)}</dd>
      <dt>Получатель</dt><dd>${esc(card.recipient)}</dd>
      <dt>Канал</dt><dd>${esc(card.channelName)}</dd>
      <dt>Страна</dt><dd>${esc(card.countryName)}</dd>
      <dt>Категория</dt><dd>${esc(card.categoryName || "нет")}</dd>
      <dt>Лимит проверен</dt><dd>${card.limitChecked ? "да" : "нет"}</dd>
      <dt>Карточка</dt><dd>${esc(card.maskedPan)}, ${esc(card.paymentSystem)} ${badge(card.cardStatus)}</dd>
      <dt>Держатель</dt><dd>${esc(card.holderName)}</dd>
      <dt>Клиент</dt><dd>${esc(card.clientName)}</dd>
      <dt>Аутентификация</dt><dd>${card.authMode ? `${esc(card.authMode)}, ${esc(card.authResult)}` : "для этого канала шага нет"}</dd>
      <dt>Показатель</dt><dd><span class="score">${card.score}</span> ${badge(card.recommendation)}, источник: ${esc(card.scoreSource)}</dd>
      <dt>Сработавшие правила</dt><dd>${rules}</dd>
      <dt>Решения</dt><dd>${decisions}</dd>
      <dt>Блокировки</dt><dd>${blocks}</dd>
      <dt>Другие операции карточки</dt><dd>${history}</dd>
    </dl>`;
}

async function loadModels() {
  const data = await gql(`{ scoreModels { id algorithm state sampleCount createdAt authorName } }`);
  const head = user.role === "руководитель";
  document.querySelector("#model-form").classList.toggle("hidden", user.role !== "аналитик");
  document.querySelector("#use-rules").classList.toggle("hidden", user.role !== "руководитель");
  document.querySelector("#model-table").innerHTML = `
    <table>
      <thead><tr><th>Версия</th><th>Алгоритм</th><th>Состояние</th><th>Инцидентов</th><th>Автор</th><th>Время</th><th></th></tr></thead>
      <tbody>
        ${data.scoreModels.length ? data.scoreModels.map((item) => `
          <tr>
            <td>${item.id}</td>
            <td>${esc(item.algorithm)}</td>
            <td>${badge(item.state)}</td>
            <td>${item.sampleCount}</td>
            <td>${esc(item.authorName)}</td>
            <td>${esc(String(item.createdAt).replace("T", " "))}</td>
            <td>${head && item.state === "проект" ? `<button type="button" data-model="${item.id}">Включить</button>` : ""}</td>
          </tr>`).join("") : `<tr><td colspan="7">Проектов нет. Показатель считают правила.</td></tr>`}
      </tbody>
    </table>`;
  document.querySelectorAll("[data-model]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        await gql(
          `mutation ($modelId: Int!) { activateModel(modelId: $modelId) { state } }`,
          { modelId: Number(button.dataset.model) },
        );
        showMessage("Версия включена. Новые операции считает она, а не правила");
        loadModels();
      } catch (error) {
        showMessage(error.message, true);
      }
    });
  });
}

document.querySelector("#use-rules").addEventListener("click", async () => {
  try {
    const data = await gql(`mutation { useRules { message } }`);
    showMessage(data.useRules.message);
    loadModels();
  } catch (error) {
    showMessage(error.message, true);
  }
});

document.querySelector("#model-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const algorithm = new FormData(event.target).get("algorithm");
  try {
    await gql(
      `mutation ($algorithm: String!) { trainModel(algorithm: $algorithm) { id state } }`,
      { algorithm },
    );
    showMessage("Проект сохранён. В показатель он войдёт после включения руководителем");
    loadModels();
  } catch (error) {
    showMessage(error.message, true);
  }
});

async function loadRules() {
  const data = await gql(`{ rules { id condition scoreWeight state createdAt decidedAt authorName approverName } }`);
  const head = user.role === "руководитель";
  document.querySelector("#rules-table").innerHTML = `
    <table>
      <thead><tr><th>Правило</th><th>Условие</th><th>Вес</th><th>Состояние</th><th>Автор</th><th>Решение</th><th></th></tr></thead>
      <tbody>
        ${data.rules.map((rule) => `
          <tr>
            <td>${rule.id}</td>
            <td>${esc(rule.condition)}</td>
            <td>${rule.scoreWeight}</td>
            <td>${badge(rule.state)}</td>
            <td>${esc(rule.authorName)}</td>
            <td>${rule.approverName ? esc(rule.approverName) : "—"}</td>
            <td>${head && rule.state === "проект" ? `<button type="button" data-approve="${rule.id}">Утвердить</button> <button type="button" class="secondary" data-reject="${rule.id}">Отклонить</button>` : ""}</td>
          </tr>`).join("")}
      </tbody>
    </table>`;
  document.querySelectorAll("[data-approve], [data-reject]").forEach((button) => {
    button.addEventListener("click", () => decideRule(button));
  });
}

async function decideRule(button) {
  const approved = button.dataset.approve !== undefined;
  const ruleId = Number(button.dataset.approve || button.dataset.reject);
  try {
    await gql(
      `mutation ($ruleId: Int!, $approved: Boolean!) {
        decideRule(ruleId: $ruleId, approved: $approved) { state }
      }`,
      { ruleId, approved },
    );
    showMessage(approved ? "Правило утверждено и участвует в оценке" : "Правило отклонено");
    loadRules();
  } catch (error) {
    showMessage(error.message, true);
  }
}

document.querySelector("#draft-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  const incidentIds = String(form.get("incidentIds")).split(",").map((item) => Number(item.trim())).filter(Boolean);
  try {
    await gql(
      `mutation ($condition: String!, $scoreWeight: Int!, $incidentIds: [Int!]!, $minAmount: String, $amountCurrency: String, $countryNot: String, $categoryCode: String) {
        draftRule(condition: $condition, scoreWeight: $scoreWeight, incidentIds: $incidentIds, minAmount: $minAmount, amountCurrency: $amountCurrency, countryNot: $countryNot, categoryCode: $categoryCode) { id state }
      }`,
      {
        condition: form.get("condition"),
        scoreWeight: Number(form.get("scoreWeight")),
        incidentIds,
        minAmount: empty(form.get("minAmount")),
        amountCurrency: empty(form.get("amountCurrency")),
        countryNot: empty(form.get("countryNot")),
        categoryCode: empty(form.get("categoryCode")),
      },
    );
    event.target.reset();
    showMessage("Проект сохранён. В оценку он пока не входит");
    loadRules();
  } catch (error) {
    showMessage(error.message, true);
  }
});

document.querySelector("#report-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadReport();
});

async function loadReport() {
  const channelCode = empty(new FormData(document.querySelector("#report-form")).get("channelCode"));
  const data = await gql(
    `query ($channelCode: String) {
      report(channelCode: $channelCode) {
        incidentCount notice channelName falsePositiveShare
        stoppedAmounts { currency amount }
        firedRules { id condition weight }
      }
    }`,
    { channelCode },
  );
  const report = data.report;
  const amounts = report.stoppedAmounts.length
    ? report.stoppedAmounts.map((item) => `${esc(item.amount)} ${esc(item.currency)}`).join(", ")
    : "нет";
  const rules = report.firedRules.length
    ? report.firedRules.map((rule) => `${rule.id}. ${esc(rule.condition)} (${rule.weight})`).join("<br>")
    : "нет";
  document.querySelector("#report-body").innerHTML = `
    <dl>
      <dt>Канал</dt><dd>${esc(report.channelName || "все")}</dd>
      <dt>Инцидентов</dt><dd>${report.incidentCount}</dd>
      <dt>Остановленные суммы</dt><dd>${amounts}</dd>
      <dt>Доля ложных</dt><dd>${report.falsePositiveShare ?? "—"}</dd>
      <dt>Замечание</dt><dd>${esc(report.notice || "нет")}</dd>
      <dt>Правила в выборке</dt><dd>${rules}</dd>
    </dl>`;
}

async function loadThreshold() {
  const data = await gql(`{ operatorThreshold { amount currency } }`);
  document.querySelector("#threshold-current").textContent = `Сейчас ${data.operatorThreshold.amount} ${data.operatorThreshold.currency}. Оператор сравнивает сумму только в этой валюте.`;
  const form = document.querySelector("#threshold-form");
  form.amount.value = data.operatorThreshold.amount;
  form.currency.value = data.operatorThreshold.currency;
}

document.querySelector("#threshold-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const data = await gql(
      `mutation ($amount: String!, $currency: String!) {
        setThreshold(amount: $amount, currency: $currency) { message }
      }`,
      { amount: form.get("amount"), currency: form.get("currency") },
    );
    showMessage(data.setThreshold.message);
    loadThreshold();
  } catch (error) {
    showMessage(error.message, true);
  }
});

async function loadStaff() {
  const data = await gql(`{ staff { id login role status fullName } }`);
  document.querySelector("#staff-table").innerHTML = `
    <table>
      <thead><tr><th>Сотрудник</th><th>Логин</th><th>Роль</th><th>Статус</th><th></th></tr></thead>
      <tbody>
        ${data.staff.map((item) => `
          <tr>
            <td>${esc(item.fullName)}</td>
            <td>${esc(item.login)}</td>
            <td>${esc(item.role)}</td>
            <td>${badge(item.status)}</td>
            <td>${item.status === "действует" ? `<button type="button" class="secondary" data-disable="${item.id}">Отключить</button>` : ""}</td>
          </tr>`).join("")}
      </tbody>
    </table>`;
  document.querySelectorAll("[data-disable]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        await gql(
          `mutation ($userId: Int!) { disableStaff(userId: $userId) { status } }`,
          { userId: Number(button.dataset.disable) },
        );
        showMessage("Учётная запись отключена");
        loadStaff();
      } catch (error) {
        showMessage(error.message, true);
      }
    });
  });
}

document.querySelector("#staff-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    await gql(
      `mutation ($login: String!, $password: String!, $role: String!, $fullName: String!) {
        createStaff(login: $login, password: $password, role: $role, fullName: $fullName) { id }
      }`,
      {
        login: form.get("login"),
        password: form.get("password"),
        role: form.get("role"),
        fullName: form.get("fullName"),
      },
    );
    event.target.reset();
    showMessage("Учётная запись создана. Пароль в списках не показывается");
    loadStaff();
  } catch (error) {
    showMessage(error.message, true);
  }
});

async function loadDictionaryAdmin() {
  const data = await gql(`{
    dictionaries {
      channels { id code name }
      countries { id code name }
      categories { id code name }
    }
  }`);
  const blocks = [
    ["channel", "Каналы", data.dictionaries.channels],
    ["country", "Страны", data.dictionaries.countries],
    ["category", "Категории получателя", data.dictionaries.categories],
  ];
  document.querySelector("#dictionary-lists").innerHTML = blocks.map(([kind, title, items]) => `
    <div class="table-wrap">
      <table>
        <thead><tr><th colspan="2">${title}</th></tr></thead>
        <tbody>
          ${items.map((item) => `<tr><td>${esc(item.code)} — ${esc(item.name)}</td><td><button type="button" class="secondary" data-kind="${kind}" data-item="${item.id}">Удалить</button></td></tr>`).join("")}
        </tbody>
      </table>
    </div>`).join("");
  document.querySelectorAll("[data-kind]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        const result = await gql(
          `mutation ($kind: String!, $itemId: Int!) {
            removeDictionary(kind: $kind, itemId: $itemId) { message }
          }`,
          { kind: button.dataset.kind, itemId: Number(button.dataset.item) },
        );
        showMessage(result.removeDictionary.message);
        loadDictionaryAdmin();
        loadDictionaries();
      } catch (error) {
        showMessage(error.message, true);
      }
    });
  });
}

document.querySelector("#dictionary-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const data = await gql(
      `mutation ($kind: String!, $code: String!, $name: String!) {
        addDictionary(kind: $kind, code: $code, name: $name) { message }
      }`,
      { kind: form.get("kind"), code: form.get("code"), name: form.get("name") },
    );
    event.target.reset();
    showMessage(data.addDictionary.message);
    loadDictionaryAdmin();
    loadDictionaries();
  } catch (error) {
    showMessage(error.message, true);
  }
});

async function loadAudit() {
  const data = await gql(`{ auditLog { id createdAt userName action objectType objectId } }`);
  document.querySelector("#audit-table").innerHTML = `
    <table>
      <thead><tr><th>Время</th><th>Сотрудник</th><th>Действие</th><th>Объект</th></tr></thead>
      <tbody>
        ${data.auditLog.map((item) => `<tr><td>${esc(item.createdAt)}</td><td>${esc(item.userName)}</td><td>${esc(item.action)}</td><td>${esc(item.objectType)} ${item.objectId}</td></tr>`).join("")}
      </tbody>
    </table>`;
}

const saved = sessionStorage.getItem("monitoring-session");
if (saved) {
  const session = JSON.parse(saved);
  if (session.token && session.user) enter(session);
}
