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
import { getEditionFieldOptions, scanEditionPhotos } from './api.js';

// "DTS-HD MA, English 5.1" -> ["DTS-HD MA", "English 5.1"] - used for the
// comma-separated Extras text field, which stores a list of strings.
function splitList(value) {
  return value
    .split(',')
    .map((v) => v.trim())
    .filter(Boolean);
}

// The sentinel option value meaning "none of the above - let me type one".
const OTHER_VALUE = '__other__';

// Fetched once and shared by every edition form on the page (add-film,
// add-another-edition, edit-edition) rather than once per form - the list
// of values in use barely changes within a single browsing session.
let fieldOptionsPromise = null;

function loadFieldOptions() {
  if (!fieldOptionsPromise) {
    fieldOptionsPromise = getEditionFieldOptions().catch((error) => {
      console.error('Failed to load edition field options', error);
      return { packaging: [], aspect_ratio: [], region: [], publisher: [], sound: [] };
    });
  }
  return fieldOptionsPromise;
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
  let soundValues = [...(existing?.sound ?? [])];

  // A <select> of already-used values plus a trailing "Other…" option,
  // paired with a text input (hidden unless "Other…" is picked) for typing
  // a value that's never been used before - see populateDropdown() below.
  function dropdownFieldHtml(field, label) {
    return `
      <label>${label}
        <select name="${field}">
          <option value="">— loading… —</option>
        </select>
        <input type="text" name="${field}_other" class="other-input" placeholder="Enter new ${label.toLowerCase()}" hidden>
      </label>
    `;
  }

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
      ${dropdownFieldHtml('packaging', 'Packaging')}
      ${dropdownFieldHtml('aspect_ratio', 'Aspect Ratio')}
      ${dropdownFieldHtml('region', 'Region')}
      <label>Discs<input type="number" name="discs" min="1" value="${existing?.discs ?? ''}"></label>
      <label>Edition Release Year<input type="number" name="release_year" value="${existing?.release_year ?? ''}"></label>
      ${dropdownFieldHtml('publisher', 'Publisher')}
    </div>
    <div class="sound-picker">
      <span class="field-label">Sound</span>
      <div class="sound-chips"></div>
      <div class="sound-add-row">
        <select class="sound-select">
          <option value="">— loading… —</option>
        </select>
        <input type="text" class="sound-other-input other-input" placeholder="Enter new sound track" hidden>
        <button type="button" class="sound-add-btn">Add</button>
      </div>
    </div>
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
  // Dropdown-with-"Other" fields: packaging, aspect ratio, region, and
  // publisher all reuse exact values already typed in elsewhere in the
  // collection (fetched once by loadFieldOptions() above), so a browse
  // filter looking for "DTS-HD MA" or "2.40:1" isn't missed because this
  // edition's value was hand-typed as a near-duplicate. "Other…" still
  // allows a genuinely new value.
  // --------------------------------------------------------------

  const DROPDOWN_FIELDS = ['packaging', 'aspect_ratio', 'region', 'publisher'];

  // Fills one <select> with `options` (plus a blank and an "Other…" entry)
  // and selects whichever one matches `currentValue` - or, if `currentValue`
  // isn't one of `options` at all, selects "Other…" and reveals `otherInput`
  // pre-filled with it, so an existing edition's value is never silently lost.
  function populateDropdown(select, otherInput, options, currentValue) {
    select.innerHTML = '';

    const blank = document.createElement('option');
    blank.value = '';
    blank.textContent = '— None —';
    select.append(blank);

    for (const value of options) {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = value;
      select.append(option);
    }

    const other = document.createElement('option');
    other.value = OTHER_VALUE;
    other.textContent = 'Other…';
    select.append(other);

    if (currentValue && options.includes(currentValue)) {
      select.value = currentValue;
      otherInput.hidden = true;
      otherInput.value = '';
    } else if (currentValue) {
      select.value = OTHER_VALUE;
      otherInput.hidden = false;
      otherInput.value = currentValue;
    } else {
      select.value = '';
      otherInput.hidden = true;
      otherInput.value = '';
    }
  }

  function wireDropdownOtherToggle(select, otherInput) {
    select.addEventListener('change', () => {
      otherInput.hidden = select.value !== OTHER_VALUE;
      if (!otherInput.hidden) otherInput.focus();
    });
  }

  // Reads one dropdown-with-other field back out as the string (or null)
  // the backend expects - whichever of the select/other-input is live.
  function readDropdown(field) {
    const select = fieldset.querySelector(`select[name="${field}"]`);
    const otherInput = fieldset.querySelector(`input[name="${field}_other"]`);
    if (select.value === OTHER_VALUE) return otherInput.value.trim() || null;
    return select.value || null;
  }

  // Same "pick from what's already used, or type something new" idea as
  // the dropdown fields above, but for sound - which is a *list* of tracks
  // per edition rather than one value, shown as removable chips.
  const soundSelect = fieldset.querySelector('.sound-select');
  const soundOtherInput = fieldset.querySelector('.sound-other-input');
  const soundChipsEl = fieldset.querySelector('.sound-chips');

  function renderSoundChips() {
    soundChipsEl.innerHTML = '';

    for (const value of soundValues) {
      const chip = document.createElement('span');
      chip.className = 'filter-chip';
      chip.innerHTML = `${escapeHtml(value)} <button type="button" aria-label="Remove sound track">&times;</button>`;
      chip.querySelector('button').addEventListener('click', () => {
        soundValues = soundValues.filter((v) => v !== value);
        renderSoundChips();
      });
      soundChipsEl.append(chip);
    }
  }

  renderSoundChips();
  wireDropdownOtherToggle(soundSelect, soundOtherInput);

  fieldset.querySelector('.sound-add-btn').addEventListener('click', () => {
    const value = soundSelect.value === OTHER_VALUE ? soundOtherInput.value.trim() : soundSelect.value;
    if (!value || soundValues.includes(value)) return;

    soundValues = [...soundValues, value];
    renderSoundChips();

    soundSelect.value = '';
    soundOtherInput.value = '';
    soundOtherInput.hidden = true;
  });

  // Populate every dropdown once the shared field-options fetch resolves -
  // the form is already fully usable before this lands, it just starts
  // with "— loading… —" as each select's only option until then.
  loadFieldOptions().then((options) => {
    for (const field of DROPDOWN_FIELDS) {
      const select = fieldset.querySelector(`select[name="${field}"]`);
      const otherInput = fieldset.querySelector(`input[name="${field}_other"]`);
      populateDropdown(select, otherInput, options[field] ?? [], existing?.[field] ?? null);
      wireDropdownOtherToggle(select, otherInput);
    }

    populateDropdown(soundSelect, soundOtherInput, options.sound ?? [], null);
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
      packaging: readDropdown('packaging'),
      aspect_ratio: readDropdown('aspect_ratio'),
      region: readDropdown('region'),
      discs: get('discs') ? Number(get('discs')) : null,
      release_year: get('release_year') ? Number(get('release_year')) : null,
      publisher: readDropdown('publisher'),
      location: get('location') || null,
      cuts: selectedExistingNames,
      new_cuts: selectedNewCuts,
      sound: [...soundValues],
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

    // Same "don't overwrite" rule as setIfPresent above, but for a
    // dropdown-with-other field: only applies if the dropdown is still on
    // its blank "— None —" option, and falls back to "Other…" (with the
    // scanned text visible) when the scanned value isn't already an option.
    const setDropdownIfPresent = (field, value) => {
      if (value === null || value === undefined || value === '') return;

      const select = fieldset.querySelector(`select[name="${field}"]`);
      const otherInput = fieldset.querySelector(`input[name="${field}_other"]`);
      if (select.value !== '') return;

      if ([...select.options].some((option) => option.value === value)) {
        select.value = value;
        otherInput.hidden = true;
      } else {
        select.value = OTHER_VALUE;
        otherInput.hidden = false;
        otherInput.value = value;
      }
    };

    setIfPresent('format', scanResult.format);
    setIfPresent('edition_name', scanResult.edition_name);
    setDropdownIfPresent('packaging', scanResult.packaging);
    setDropdownIfPresent('aspect_ratio', scanResult.aspect_ratio);
    setDropdownIfPresent('region', scanResult.region);
    setIfPresent('discs', scanResult.discs);
    setIfPresent('release_year', scanResult.release_year);
    setDropdownIfPresent('publisher', scanResult.publisher);

    for (const value of scanResult.sound ?? []) {
      if (!soundValues.includes(value)) soundValues = [...soundValues, value];
    }
    if (scanResult.sound?.length) renderSoundChips();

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
