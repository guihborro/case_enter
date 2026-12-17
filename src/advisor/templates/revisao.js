// The advisor sheet's only script: it rewrites the advisor.yaml text (section 5) from the boxes
// ticked on the page. It sends nothing anywhere; the advisor copies the text and saves it.
(() => {
  const yaml = document.getElementById("decisions-yaml");
  const state = document.getElementById("decisions-status");
  const note = document.getElementById("note");
  const groups = JSON.parse(document.getElementById("limit-groups").textContent);
  const header = yaml.textContent.split("\n").filter((line) => line.startsWith("#"));
  const current = yaml.textContent;

  // The values of the ticked boxes that carry a data-<name> attribute, in page order.
  const ticked = (name) =>
    [...document.querySelectorAll(`input[data-${name}]:checked`)].map((box) => box.dataset[name]);

  function update() {
    const remove = ticked("remove");
    yaml.textContent = [
      ...header,
      `remove: ${JSON.stringify(remove)}`,
      `keep: ${JSON.stringify(ticked("keep"))}`,
      `confirmed: ${JSON.stringify(ticked("confirm"))}`,
      `note: ${JSON.stringify(note.value.trim())}`,
    ].join("\n");
    // The same limit the command applies (src/rules/candidates.py), so the advisor sees it now.
    const refused = groups.filter((g) => g.ids.every((id) => remove.includes(id))).map((g) => g.rule);
    if (refused.length) {
      state.textContent = `O comando vai recusar estas decisões: ${refused.join("; ")}.`;
      state.className = "state-line refused";
    } else if (yaml.textContent === current) {
      state.textContent = "Nenhuma mudança: esta é a versão atual.";
      state.className = "state-line";
    } else {
      state.textContent = "Há mudanças: copie o texto, salve como advisor.yaml nesta pasta e rode o comando.";
      state.className = "state-line changed";
    }
  }

  document.addEventListener("change", update);
  note.addEventListener("input", update);
  document.getElementById("copy").addEventListener("click", async (event) => {
    try {
      await navigator.clipboard.writeText(yaml.textContent);
    } catch {
      const range = document.createRange(); // where the clipboard is not allowed: select the text to copy by hand
      range.selectNodeContents(yaml);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      document.execCommand("copy");
    }
    event.target.textContent = "Copiado";
    setTimeout(() => (event.target.textContent = "Copiar"), 1500);
  });
  update();
})();
