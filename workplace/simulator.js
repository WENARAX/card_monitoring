const message = document.querySelector("#simulator-message");
const internet = document.querySelector("#internet-fields");
const form = document.querySelector("#simulator-form");

function note(text, isError) {
  message.textContent = text || "";
  message.classList.toggle("hidden", !text);
  message.classList.toggle("error", Boolean(isError));
}

function options(items, field) {
  return items.map((item) => `<option value="${esc(item.code || item.id)}">${esc(item.name || item.maskedPan)}</option>`).join("");
}

async function prepare() {
  const data = await gql(`{
    intakeForm {
      channels { code name }
      countries { code name }
      categories { code name }
      cards { id maskedPan status holderName }
    }
  }`);
  form.channelCode.innerHTML = options(data.intakeForm.channels);
  form.countryCode.innerHTML = options(data.intakeForm.countries);
  form.categoryCode.innerHTML = `<option value="">нет</option>` + options(data.intakeForm.categories);
  form.cardId.innerHTML = data.intakeForm.cards.map((card) => (
    `<option value="${card.id}">${esc(card.maskedPan)} — ${esc(card.holderName)}, ${esc(card.status)}</option>`
  )).join("");
  toggleInternet();
}

function toggleInternet() {
  internet.classList.toggle("hidden", form.channelCode.value !== "internet");
}

form.channelCode.addEventListener("change", toggleInternet);

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const values = new FormData(form);
  const internetChannel = values.get("channelCode") === "internet";
  const variables = {
    cardId: Number(values.get("cardId")),
    channelCode: values.get("channelCode"),
    countryCode: values.get("countryCode"),
    categoryCode: values.get("categoryCode") || null,
    amount: values.get("amount"),
    currency: values.get("currency"),
    recipient: values.get("recipient"),
    limitChecked: values.get("limitChecked") === "true",
    authMode: internetChannel ? values.get("authMode") : null,
    authResult: internetChannel ? values.get("authResult") : null,
    deviceSummary: internetChannel ? values.get("deviceSummary") : null,
    merchantSummary: internetChannel ? values.get("merchantSummary") : null,
    externalVerdict: internetChannel ? values.get("externalVerdict") || null : null,
  };
  try {
    const data = await gql(
      `mutation (
        $cardId: Int!, $channelCode: String!, $countryCode: String!, $categoryCode: String,
        $amount: String!, $currency: String!, $recipient: String!, $limitChecked: Boolean!,
        $authMode: String, $authResult: String, $deviceSummary: String, $merchantSummary: String, $externalVerdict: String
      ) {
        receiveOperation(
          cardId: $cardId, channelCode: $channelCode, countryCode: $countryCode, categoryCode: $categoryCode,
          amount: $amount, currency: $currency, recipient: $recipient, limitChecked: $limitChecked,
          authMode: $authMode, authResult: $authResult, deviceSummary: $deviceSummary,
          merchantSummary: $merchantSummary, externalVerdict: $externalVerdict
        ) { id score recommendation authMode maskedPan }
      }`,
      variables,
    );
    const card = data.receiveOperation;
    note("");
    document.querySelector("#simulator-result").innerHTML = `
      <dl>
        <dt>Операция</dt><dd>${card.id}</dd>
        <dt>Карточка</dt><dd>${esc(card.maskedPan)}</dd>
        <dt>Режим аутентификации</dt><dd>${esc(card.authMode || "шага не было")}</dd>
        <dt>Показатель</dt><dd>${card.score}</dd>
        <dt>Рекомендация</dt><dd>${esc(card.recommendation)}</dd>
      </dl>`;
  } catch (error) {
    note(error.message, true);
  }
});

prepare().catch((error) => note(error.message, true));
