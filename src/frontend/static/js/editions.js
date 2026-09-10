// ==============================================================
// EDITIONS — the reusable "Physical Edition" form component
// ==============================================================
/*
 * Builds and wires the "Physical Edition" form - the block of fields for
 * one disc (format, cuts, packaging, etc.), including the optional
 * photo-scan feature that OCRs a disc case to prefill it. This is a single
 * reusable component (createEditionFieldset), not a page of its own -
 * search.js uses it when adding a new film's first edition, detail.js uses
 * it both for adding another edition and for editing an existing one.
 */

import { escapeHtml } from './dom.js';
import { scanEditionPhotos } from './api.js';

// "DTS-HD MA, English 5.1" -> ["DTS-HD MA", "English 5.1"] - used for the
// comma-separated Sound/Extras text fields, which store a list of strings.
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
 * Returns { element, collect(), prefillFrom() } - collect() reads the
 * current form state into an EditionIn/EditionPatchIn-shaped plain object;
 * prefillFrom() applies an EditionScanOut (from photo-scanning a disc case)
 * onto the form without overwriting fields the user already filled in.
 */
export function createEditionFieldset(availableCuts, existing = null) {
  const fieldset = document.createElement('fieldset');
  fieldset.className = 'edition-fieldset';

  const existingCutNames = existing ? existing.cuts : [];
  let allCutNames = availableCuts.map((c) => c.name);
  const newCuts = [];

  fieldset.innerHTML = `
    <legend>Physical Edition</legend>
    <div class="scan-block">
      <span class="field-label">Scan packaging photos (optional)</span>
      <div class="scan-slot">
        <span class="scan-slot-name">Front</span>
        <button type="button" class="scan-camera-btn" data-slot="front">Take Photo</button>
        <button type="button" class="scan-gallery-btn" data-slot="front">Choose Photo</button>
        <span class="scan-slot-filename" data-slot="front"></span>
        <input type="file" class="scan-camera-input" data-slot="front" accept="image/*" capture="environment" hidden>
        <input type="file" class="scan-gallery-input" data-slot="front" accept="image/*" hidden>
      </div>
      <div class="scan-slot">
        <span class="scan-slot-name">Back</span>
        <button type="button" class="scan-camera-btn" data-slot="back">Take Photo</button>
        <button type="button" class="scan-gallery-btn" data-slot="back">Choose Photo</button>
        <span class="scan-slot-filename" data-slot="back"></span>
        <input type="file" class="scan-camera-input" data-slot="back" accept="image/*" capture="environment" hidden>
        <input type="file" class="scan-gallery-input" data-slot="back" accept="image/*" hidden>
      </div>
      <button type="button" class="scan-btn">Scan Photos</button>
      <span class="scan-status error-state"></span>
    </div>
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

  // --------------------------------------------------------------
  // Cuts picker: a checkbox per cut the film already has, plus a small
  // form to define a brand new one inline (e.g. this disc is the first
  // place "Director's Cut" has ever been recorded for this film)
  // --------------------------------------------------------------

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

  // Adds a new cut and checks it. Shared by the "Add cut" button (reading
  // its three inputs) and prefillFrom() (passing scanned PreviewCut values).
  function addNewCut(name, runtime, bbfc) {
    if (!name || allCutNames.includes(name)) return;

    allCutNames = [...allCutNames, name];
    newCuts.push({ name, runtime: runtime ?? null, bbfc: bbfc ?? null });

    renderCutCheckboxes();
    const newCheckbox = [...cutsContainer.querySelectorAll('input')].find((i) => i.value === name);
    if (newCheckbox) newCheckbox.checked = true;
  }

  fieldset.querySelector('.add-cut-btn').addEventListener('click', () => {
    const nameInput = fieldset.querySelector('.new-cut-name');
    const runtimeInput = fieldset.querySelector('.new-cut-runtime');
    const bbfcInput = fieldset.querySelector('.new-cut-bbfc');

    addNewCut(
      nameInput.value.trim(),
      runtimeInput.value ? Number(runtimeInput.value) : null,
      bbfcInput.value.trim() || null,
    );

    nameInput.value = '';
    runtimeInput.value = '';
    bbfcInput.value = '';
  });

  // --------------------------------------------------------------
  // Reading the form back out, as a plain object shaped like the
  // backend's EditionIn/EditionPatchIn schema (see src/backend/schemas.py)
  // --------------------------------------------------------------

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

  // Applies an EditionScanOut onto the form. Never overwrites a field the
  // user already filled in - only sets fields the scan actually found.
  function prefillFrom(scanResult) {
    const setIfPresent = (name, value) => {
      if (value === null || value === undefined || value === '') return;
      fieldset.querySelector(`[name="${name}"]`).value = value;
    };

    setIfPresent('format', scanResult.format);
    setIfPresent('edition_name', scanResult.edition_name);
    setIfPresent('packaging', scanResult.packaging);
    setIfPresent('aspect_ratio', scanResult.aspect_ratio);
    setIfPresent('region', scanResult.region);
    setIfPresent('discs', scanResult.discs);
    setIfPresent('release_year', scanResult.release_year);
    setIfPresent('publisher', scanResult.publisher);

    if (scanResult.sound?.length) setIfPresent('sound', scanResult.sound.join(', '));
    if (scanResult.extras?.length) setIfPresent('extras', scanResult.extras.join(', '));

    for (const cut of scanResult.cuts ?? []) {
      addNewCut(cut.name, cut.runtime, cut.bbfc);
    }
  }

  // --------------------------------------------------------------
  // Photo-scan feature: take/choose front & back photos of the disc
  // case, send them to the backend's OCR endpoint, and prefill whatever it
  // could confidently read (see prefillFrom() above)
  // --------------------------------------------------------------

  // Two file inputs per slot (camera-forcing + plain gallery picker) since
  // Android's file-input behavior varies: with `capture` it opens the
  // camera directly, without it some versions jump straight to the system
  // Photo Picker and skip the camera option entirely - offering both as
  // separate buttons is the only reliable way to get both paths.
  const scanFiles = { front: null, back: null };

  for (const slot of ['front', 'back']) {
    const cameraInput = fieldset.querySelector(`.scan-camera-input[data-slot="${slot}"]`);
    const galleryInput = fieldset.querySelector(`.scan-gallery-input[data-slot="${slot}"]`);
    const filenameEl = fieldset.querySelector(`.scan-slot-filename[data-slot="${slot}"]`);

    fieldset.querySelector(`.scan-camera-btn[data-slot="${slot}"]`).addEventListener('click', () => cameraInput.click());
    fieldset.querySelector(`.scan-gallery-btn[data-slot="${slot}"]`).addEventListener('click', () => galleryInput.click());

    const handleChange = (input) => {
      const file = input.files[0];
      if (!file) return;
      scanFiles[slot] = file;
      filenameEl.textContent = file.name;
    };
    cameraInput.addEventListener('change', () => handleChange(cameraInput));
    galleryInput.addEventListener('change', () => handleChange(galleryInput));
  }

  const scanBtn = fieldset.querySelector('.scan-btn');
  const scanStatus = fieldset.querySelector('.scan-status');

  scanBtn.addEventListener('click', async () => {
    const frontFile = scanFiles.front;
    const backFile = scanFiles.back;
    scanStatus.textContent = '';

    if (!frontFile && !backFile) {
      scanStatus.textContent = 'Choose at least one photo';
      return;
    }

    const originalLabel = scanBtn.textContent;
    scanBtn.disabled = true;
    scanBtn.textContent = 'Scanning…';

    try {
      const result = await scanEditionPhotos(frontFile, backFile);
      prefillFrom(result);
    } catch (error) {
      scanStatus.textContent = error.message;
    } finally {
      scanBtn.disabled = false;
      scanBtn.textContent = originalLabel;
    }
  });

  return { element: fieldset, collect, prefillFrom };
}
