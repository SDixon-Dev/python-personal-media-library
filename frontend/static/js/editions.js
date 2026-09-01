import { escapeHtml } from './dom.js';

function splitList(value) {
  return value
    .split(',')
    .map((v) => v.trim())
    .filter(Boolean);
}

/**
 * Builds a physical-edition form (format, edition name, cuts picker with
 * inline "add a new cut", location, and the remaining optional fields).
 * Shared by the add-film flow (search.js) and the edit flow (detail.js).
 *
 * `existing` optionally pre-fills the form from an EditionOut for editing.
 * Returns { element, collect() } - collect() reads the current form state
 * into an EditionIn/EditionPatchIn-shaped plain object.
 */
export function createEditionFieldset(availableCuts, existing = null) {
  const fieldset = document.createElement('fieldset');
  fieldset.className = 'edition-fieldset';

  const existingCutNames = existing ? existing.cuts : [];
  let allCutNames = availableCuts.map((c) => c.name);
  const newCuts = [];

  fieldset.innerHTML = `
    <legend>Physical Edition</legend>
    <label>Format
      <select name="format">
        <option value="Blu-ray">Blu-ray</option>
        <option value="DVD">DVD</option>
        <option value="4K UHD Blu-ray">4K UHD Blu-ray</option>
      </select>
    </label>
    <label>Edition Name
      <input type="text" name="edition_name" value="${escapeHtml(existing?.edition_name ?? 'Standard Edition')}">
    </label>
    <div class="cuts-picker">
      <span class="field-label">Cut(s)</span>
      <div class="cuts-checkboxes"></div>
      <div class="new-cut-row">
        <input type="text" class="new-cut-name" placeholder="Add a new cut name">
        <input type="number" class="new-cut-runtime" placeholder="Runtime (min)">
        <input type="text" class="new-cut-bbfc" placeholder="BBFC">
        <button type="button" class="add-cut-btn">Add cut</button>
      </div>
    </div>
    <label>Location
      <input type="text" name="location" placeholder="e.g. Blu-ray Collection" value="${escapeHtml(existing?.location ?? '')}">
    </label>
    <div class="two-col">
      <label>Packaging<input type="text" name="packaging" value="${escapeHtml(existing?.packaging ?? '')}"></label>
      <label>Aspect Ratio<input type="text" name="aspect_ratio" value="${escapeHtml(existing?.aspect_ratio ?? '')}"></label>
      <label>Region<input type="text" name="region" value="${escapeHtml(existing?.region ?? '')}"></label>
      <label>Discs<input type="number" name="discs" min="1" value="${existing?.discs ?? ''}"></label>
      <label>Edition Release Year<input type="number" name="release_year" value="${existing?.release_year ?? ''}"></label>
      <label>Publisher<input type="text" name="publisher" value="${escapeHtml(existing?.publisher ?? '')}"></label>
    </div>
    <label>Sound (comma-separated)<input type="text" name="sound" placeholder="e.g. DTS-HD MA 5.1" value="${escapeHtml((existing?.sound ?? []).join(', '))}"></label>
    <label>Extras (comma-separated)<input type="text" name="extras" placeholder="e.g. Commentary, Deleted Scenes" value="${escapeHtml((existing?.extras ?? []).join(', '))}"></label>
  `;

  if (existing) {
    fieldset.querySelector('[name="format"]').value = existing.format;
  }

  const cutsContainer = fieldset.querySelector('.cuts-checkboxes');

  function renderCutCheckboxes() {
    cutsContainer.innerHTML = '';

    for (const name of allCutNames) {
      const label = document.createElement('label');
      label.className = 'cut-checkbox';

      const input = document.createElement('input');
      input.type = 'checkbox';
      input.value = name;
      input.checked = existing
        ? existingCutNames.includes(name)
        : allCutNames.length === 1;

      label.append(input, document.createTextNode(` ${name}`));
      cutsContainer.append(label);
    }
  }

  renderCutCheckboxes();

  fieldset.querySelector('.add-cut-btn').addEventListener('click', () => {
    const nameInput = fieldset.querySelector('.new-cut-name');
    const runtimeInput = fieldset.querySelector('.new-cut-runtime');
    const bbfcInput = fieldset.querySelector('.new-cut-bbfc');
    const name = nameInput.value.trim();

    if (!name || allCutNames.includes(name)) {
      nameInput.value = '';
      return;
    }

    allCutNames = [...allCutNames, name];
    newCuts.push({
      name,
      runtime: runtimeInput.value ? Number(runtimeInput.value) : null,
      bbfc: bbfcInput.value.trim() || null,
    });

    renderCutCheckboxes();
    const newCheckbox = [...cutsContainer.querySelectorAll('input')].find((i) => i.value === name);
    if (newCheckbox) newCheckbox.checked = true;

    nameInput.value = '';
    runtimeInput.value = '';
    bbfcInput.value = '';
  });

  function collect() {
    const get = (name) => fieldset.querySelector(`[name="${name}"]`).value.trim();

    const selectedNames = [...cutsContainer.querySelectorAll('input:checked')].map((i) => i.value);
    const selectedNewCuts = newCuts.filter((c) => selectedNames.includes(c.name));
    const selectedExistingNames = selectedNames.filter((name) => !selectedNewCuts.some((c) => c.name === name));

    return {
      format: get('format'),
      edition_name: get('edition_name') || 'Standard Edition',
      packaging: get('packaging') || null,
      aspect_ratio: get('aspect_ratio') || null,
      region: get('region') || null,
      discs: get('discs') ? Number(get('discs')) : null,
      release_year: get('release_year') ? Number(get('release_year')) : null,
      publisher: get('publisher') || null,
      location: get('location') || null,
      cuts: selectedExistingNames,
      new_cuts: selectedNewCuts,
      sound: splitList(get('sound')),
      extras: splitList(get('extras')),
    };
  }

  return { element: fieldset, collect };
}
