/* Jolicraft block gallery — Vite + vanilla three.js viewer. */
import './style.css';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

(() => {
  'use strict';

  const PACK_FILES = {
    jolicraft: 'data/jolicraft.js',
    spooky: 'data/spooky.js',
  };

  const state = {
    pack: 'jolicraft',
    lang: 'zh_cn',
    data: null,
    blocks: [],
    byId: new Map(),
    categories: [],
    category: 'all',
    subcategory: 'all',
    filtered: [],
    selected: null,
    texture: null,
    cutout: null,
    blend: null,
    mesh: null,
    shadow: null,
    autoRotate: true,
    lastByPack: {},
    loadToken: 0,
  };

  const ui = {
    body: document.body,
    canvas: document.getElementById('scene'),
    stage: document.querySelector('.stage'),
    packTitle: document.getElementById('pack-title'),
    packSubtitle: document.getElementById('pack-subtitle'),
    packButtons: Array.from(document.querySelectorAll('.pack-switch button')),
    lang: document.getElementById('lang'),
    search: document.getElementById('search'),
    count: document.getElementById('count'),
    categories: document.getElementById('categories'),
    subcategories: document.getElementById('subcategories'),
    list: document.getElementById('block-list'),
    random: document.getElementById('random'),
    blockName: document.getElementById('block-name'),
    blockMeta: document.getElementById('block-meta'),
    copyId: document.getElementById('copy-id'),
    index: document.getElementById('index'),
    spin: document.getElementById('spin'),
    loading: document.getElementById('loading'),
  };

  let renderer;
  let scene;
  let camera;
  let controls;
  let filterTimer = 0;
  let copyTimer = 0;

  initScene();
  bindUI();
  loadPack('jolicraft');

  function initScene() {
    renderer = new THREE.WebGLRenderer({
      canvas: ui.canvas,
      antialias: true,
      alpha: true,
      powerPreference: 'high-performance',
    });
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(32, 1, 0.1, 100);
    camera.position.set(2.1, 1.9, 3.2);

    controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.enablePan = false;
    controls.minPolarAngle = 0.1;
    controls.maxPolarAngle = Math.PI / 2 - 0.015;
    controls.minDistance = 1.2;
    controls.maxDistance = 14;
    controls.autoRotate = state.autoRotate;
    controls.autoRotateSpeed = 1.35;
    controls.target.set(0, 0.5, 0);

    state.shadow = makeShadow();
    state.shadow.visible = false;
    scene.add(state.shadow);

    if (window.ResizeObserver) {
      new ResizeObserver(resize).observe(ui.stage);
    } else {
      window.addEventListener('resize', resize);
    }
    resize();
    animate();
  }

  function makeShadow() {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 256;
    const context = canvas.getContext('2d');
    const gradient = context.createRadialGradient(128, 128, 10, 128, 128, 124);
    gradient.addColorStop(0, 'rgba(0, 0, 0, 0.5)');
    gradient.addColorStop(0.42, 'rgba(0, 0, 0, 0.28)');
    gradient.addColorStop(1, 'rgba(0, 0, 0, 0)');
    context.fillStyle = gradient;
    context.fillRect(0, 0, 256, 256);

    const texture = new THREE.CanvasTexture(canvas);
    texture.needsUpdate = true;
    const material = new THREE.MeshBasicMaterial({
      map: texture,
      transparent: true,
      depthWrite: false,
      opacity: 0.9,
      side: THREE.DoubleSide,
    });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), material);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.y = 0.002;
    mesh.renderOrder = 0;
    return mesh;
  }

  function resize() {
    const width = Math.max(1, ui.stage.clientWidth);
    const height = Math.max(1, ui.stage.clientHeight);
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
  }

  function animate() {
    requestAnimationFrame(animate);
    controls.update();
    renderer.render(scene, camera);
  }

  function bindUI() {
    ui.packButtons.forEach((button) => {
      button.addEventListener('click', () => loadPack(button.dataset.pack));
    });

    ui.lang.addEventListener('change', () => {
      state.lang = ui.lang.value;
      refreshLabels();
    });

    ui.search.addEventListener('input', () => {
      window.clearTimeout(filterTimer);
      filterTimer = window.setTimeout(() => applyFilter(ui.search.value), 70);
    });

    ui.search.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        ui.search.value = '';
        applyFilter('');
        ui.search.blur();
      }
    });

    ui.random.addEventListener('click', () => {
      if (!state.filtered.length) return;
      const block = state.filtered[Math.floor(Math.random() * state.filtered.length)];
      selectBlock(block, true);
    });

    ui.copyId.addEventListener('click', copyBlockId);

    ui.spin.addEventListener('click', () => {
      state.autoRotate = !state.autoRotate;
      controls.autoRotate = state.autoRotate;
      ui.spin.classList.toggle('active', state.autoRotate);
      ui.spin.setAttribute('aria-pressed', String(state.autoRotate));
    });

    document.addEventListener('keydown', (event) => {
      if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
      if (!state.filtered.length) return;
      event.preventDefault();
      const current = state.filtered.indexOf(state.selected);
      const offset = event.key === 'ArrowDown' ? 1 : -1;
      const next = (Math.max(current, 0) + offset + state.filtered.length) % state.filtered.length;
      selectBlock(state.filtered[next], true);
    });
  }

  async function loadPack(id = state.pack) {
    if (!PACK_FILES[id]) return;
    const token = ++state.loadToken;
    setLoading(true, '正在加载方块…');
    setActivePack(id);

    try {
      const data = await ensureData(id);
      if (token !== state.loadToken) return;
      const texture = await loadAtlasTexture(data.atlas);
      if (token !== state.loadToken) {
        texture.dispose();
        return;
      }
      applyPack(id, data, texture);
      setLoading(false);
    } catch (error) {
      console.error(error);
      if (token === state.loadToken) {
        setLoading(true, '加载失败：' + error.message, true);
      }
    }
  }

  function setActivePack(pack) {
    ui.packButtons.forEach((button) => {
      const active = button.dataset.pack === pack;
      button.classList.toggle('active', active);
      button.setAttribute('aria-selected', String(active));
    });
  }

  function ensureData(id) {
    if (window.BLOCK_PACKS && window.BLOCK_PACKS[id]) {
      return Promise.resolve(window.BLOCK_PACKS[id]);
    }
    return new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = PACK_FILES[id];
      script.async = true;
      script.onload = () => {
        const data = window.BLOCK_PACKS && window.BLOCK_PACKS[id];
        if (data) resolve(data);
        else reject(new Error('数据文件缺少 ' + id));
      };
      script.onerror = () => reject(new Error('无法读取 ' + PACK_FILES[id]));
      document.head.appendChild(script);
    });
  }

  function loadAtlasTexture(url) {
    return new Promise((resolve, reject) => {
      const loader = new THREE.TextureLoader();
      const texture = loader.load(
        url,
        () => {
          texture.colorSpace = THREE.SRGBColorSpace;
          texture.magFilter = THREE.NearestFilter;
          texture.minFilter = THREE.NearestFilter;
          texture.generateMipmaps = false;
          texture.flipY = false;
          texture.wrapS = THREE.ClampToEdgeWrapping;
          texture.wrapT = THREE.ClampToEdgeWrapping;
          texture.needsUpdate = true;
          resolve(texture);
        },
        undefined,
        () => reject(new Error('贴图图集解码失败'))
      );
    });
  }

  function applyPack(id, data, texture) {
    state.pack = id;
    setActivePack(id);
    ui.body.dataset.pack = id;
    document.documentElement.style.setProperty('--accent', data.accent || '#e2b45c');
    document.title = data.title + ' 方块画廊';

    disposeStage();
    state.data = data;
    state.blocks = data.blocks;
    state.byId = new Map(data.blocks.map((block) => [block.id, block]));
    state.texture = texture;
    state.cutout = new THREE.MeshBasicMaterial({
      map: texture,
      vertexColors: true,
      alphaTest: 0.5,
      side: THREE.DoubleSide,
    });
    state.blend = new THREE.MeshBasicMaterial({
      map: texture,
      vertexColors: true,
      transparent: true,
      alphaTest: 0.01,
      depthWrite: false,
      side: THREE.DoubleSide,
    });

    ui.packTitle.textContent = data.title;
    ui.packSubtitle.textContent = data.subtitle;
    ui.search.value = '';
    state.categories = Array.isArray(data.categories) ? data.categories : [];
    state.category = 'all';
    state.subcategory = 'all';
    state.filtered = data.blocks;
    populateLanguages(data.languages);
    renderCategories();
    renderSubcategories();

    renderList();
    updateCount();

    const remembered = state.lastByPack[id];
    const block =
      (remembered && state.byId.get(remembered)) ||
      preferredBlock() ||
      state.blocks[0] ||
      null;
    if (block) {
      selectBlock(block, true);
    } else {
      clearSelection();
    }
  }

  function preferredBlock() {
    const featured = ['grass_block', 'stone', 'oak_planks', 'glass', 'torch', 'oak_log', 'diamond_ore'];
    for (const id of featured) {
      const block = state.byId.get(id);
      if (block) return block;
    }
    return null;
  }

  function disposeStage() {
    if (state.mesh) {
      scene.remove(state.mesh);
      state.mesh.geometry.dispose();
      state.mesh = null;
    }
    if (state.texture) {
      state.texture.dispose();
      state.texture = null;
    }
    if (state.cutout) {
      state.cutout.dispose();
      state.cutout = null;
    }
    if (state.blend) {
      state.blend.dispose();
      state.blend = null;
    }
    state.shadow.visible = false;
  }

  function blockName(block) {
    if (!block) return '';
    const names = block.names || {};
    return names[state.lang] || names.en_us || block.label || block.id;
  }

  function populateLanguages(languages) {
    if (!Array.isArray(languages) || !languages.length) return;
    const signature = languages.map((language) => language.code).join(',');
    if (ui.lang.dataset.signature !== signature) {
      const fragment = document.createDocumentFragment();
      for (const language of languages) {
        const option = document.createElement('option');
        option.value = language.code;
        option.textContent = language.label;
        fragment.appendChild(option);
      }
      ui.lang.replaceChildren(fragment);
      ui.lang.dataset.signature = signature;
    }
    const codes = new Set(languages.map((language) => language.code));
    if (!codes.has(state.lang)) {
      state.lang = codes.has('zh_cn') ? 'zh_cn' : languages[0].code;
    }
    ui.lang.value = state.lang;
  }

  function refreshLabels() {
    for (const button of ui.list.querySelectorAll('button[data-id]')) {
      const block = state.byId.get(button.dataset.id);
      const label = button.querySelector('.item-label');
      if (block && label) label.textContent = blockName(block);
    }
    updateSelectionText();
  }

  function normalize(text) {
    return String(text).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  }

  function matchesQuery(block, query) {
    if (normalize(block.id).includes(query)) return true;
    if (block.label && normalize(block.label).includes(query)) return true;
    if (block.names) {
      for (const name of Object.values(block.names)) {
        if (typeof name === 'string' && normalize(name).includes(query)) return true;
      }
    }
    return false;
  }

  function findCategory(categoryId) {
    return state.categories.find((entry) => entry.id === categoryId);
  }

  function blockCategory(block) {
    return block.category || 'misc';
  }

  function blockCategoryText(block) {
    const categoryId = blockCategory(block);
    const category = findCategory(categoryId);
    if (!category) return '杂项';
    if (block.subcategory && Array.isArray(category.children)) {
      const child = category.children.find((entry) => entry.id === block.subcategory);
      if (child) return category.label + ' · ' + child.label;
    }
    return category.label;
  }

  function categoryChildren(categoryId) {
    const category = findCategory(categoryId);
    return category && Array.isArray(category.children) ? category.children : [];
  }

  function matchesCategory(block) {
    if (state.category === 'all') return true;
    if (blockCategory(block) !== state.category) return false;
    if (state.category === 'building' && state.subcategory !== 'all') {
      return block.subcategory === state.subcategory;
    }
    return true;
  }

  function renderCategories() {
    ui.categories.hidden = !state.categories.length;
    const entries = [{ id: 'all', label: '全部' }, ...state.categories];
    const fragment = document.createDocumentFragment();
    for (const category of entries) {
      const button = document.createElement('button');
      const active = category.id === state.category;
      button.type = 'button';
      button.className = 'category-chip';
      button.dataset.category = category.id;
      button.textContent = category.label;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
      button.addEventListener('click', () => setCategory(category.id));
      fragment.appendChild(button);
    }
    ui.categories.replaceChildren(fragment);
  }

  function setCategory(categoryId) {
    if (state.category === categoryId) return;
    state.category = categoryId;
    state.subcategory = 'all';
    for (const button of ui.categories.querySelectorAll('button[data-category]')) {
      const active = button.dataset.category === categoryId;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
    }
    renderSubcategories();
    applyFilter(ui.search.value);
  }

  function renderSubcategories() {
    const children = categoryChildren(state.category);
    ui.subcategories.hidden = !children.length;
    if (!children.length) {
      ui.subcategories.replaceChildren();
      return;
    }
    const entries = [{ id: 'all', label: '全部建筑' }, ...children];
    const fragment = document.createDocumentFragment();
    for (const child of entries) {
      const button = document.createElement('button');
      const active = child.id === state.subcategory;
      button.type = 'button';
      button.className = 'category-chip';
      button.dataset.subcategory = child.id;
      button.textContent = child.label;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
      button.addEventListener('click', () => setSubcategory(child.id));
      fragment.appendChild(button);
    }
    ui.subcategories.replaceChildren(fragment);
  }

  function setSubcategory(subcategoryId) {
    if (state.subcategory === subcategoryId) return;
    state.subcategory = subcategoryId;
    for (const button of ui.subcategories.querySelectorAll('button[data-subcategory]')) {
      const active = button.dataset.subcategory === subcategoryId;
      button.classList.toggle('active', active);
      button.setAttribute('aria-pressed', String(active));
    }
    applyFilter(ui.search.value);
  }

  function renderList() {
    const fragment = document.createDocumentFragment();
    for (const block of state.filtered) {
      const item = document.createElement('li');
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.id = block.id;
      button.title = block.id;
      if (state.selected === block) button.classList.add('active');

      const swatch = document.createElement('span');
      swatch.className = 'swatch';
      const [r, g, b] = block.color || [128, 128, 128];
      swatch.style.background = 'rgb(' + r + ',' + g + ',' + b + ')';

      const label = document.createElement('span');
      label.className = 'item-label';
      label.textContent = blockName(block);

      button.append(swatch, label);
      button.addEventListener('click', () => selectBlock(block, true));
      item.appendChild(button);
      fragment.appendChild(item);
    }
    ui.list.replaceChildren(fragment);
    if (!state.filtered.length) {
      const empty = document.createElement('li');
      empty.className = 'empty';
      empty.textContent = '没有匹配的方块';
      ui.list.appendChild(empty);
    }
    updateActive();
  }

  function updateCount() {
    const total = state.blocks.length;
    const shown = state.filtered.length;
    ui.count.textContent = shown === total ? '共 ' + total + ' 个方块' : '显示 ' + shown + ' / ' + total;
  }

  function applyFilter(rawQuery) {
    const query = normalize(rawQuery.trim());
    state.filtered = state.blocks.filter(
      (block) => matchesCategory(block) && (!query || matchesQuery(block, query))
    );
    renderList();
    updateCount();

    if (state.filtered.length) {
      if (!state.selected || !state.filtered.includes(state.selected)) {
        selectBlock(state.filtered[0], true);
      } else {
        updateSelectionText();
        updateActive(true);
      }
    } else if (state.selected) {
      clearSelection();
    }
  }

  function selectBlock(block, scrollIntoView) {
    if (!block) return;
    state.selected = block;
    state.lastByPack[state.pack] = block.id;
    updateSelectionText();
    updateActive(scrollIntoView);
    buildStage(block);
  }

  function clearSelection() {
    state.selected = null;
    ui.blockName.textContent = '—';
    ui.blockMeta.textContent = '';
    ui.index.textContent = '';
    resetCopyButton();
    ui.copyId.disabled = true;
    if (state.mesh) {
      scene.remove(state.mesh);
      state.mesh.geometry.dispose();
      state.mesh = null;
    }
    state.shadow.visible = false;
    updateActive();
  }

  function updateSelectionText() {
    const block = state.selected;
    if (!block) return;
    ui.blockName.textContent = blockName(block);
    ui.blockMeta.textContent =
      block.id + ' · ' + block.shades.length + ' 个面 · ' + blockCategoryText(block);
    resetCopyButton();
    ui.copyId.disabled = false;
    const position = state.filtered.indexOf(block);
    ui.index.textContent = position >= 0 ? position + 1 + ' / ' + state.filtered.length : '';
  }

  function updateActive(scrollIntoView) {
    const previous = ui.list.querySelector('button.active');
    if (previous) previous.classList.remove('active');
    if (!state.selected) return;
    const active = ui.list.querySelector('button[data-id="' + state.selected.id + '"]');
    if (active) {
      active.classList.add('active');
      if (scrollIntoView) active.scrollIntoView({ block: 'center' });
    }
  }

  async function copyBlockId() {
    const block = state.selected;
    if (!block) return;
    try {
      await copyText(block.id);
      if (state.selected === block) flashCopy('已复制');
    } catch {
      if (state.selected === block) flashCopy('复制失败');
    }
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(() => legacyCopy(text));
    }
    return legacyCopy(text);
  }

  function legacyCopy(text) {
    return new Promise((resolve, reject) => {
      const area = document.createElement('textarea');
      area.value = text;
      area.readOnly = true;
      area.style.position = 'fixed';
      area.style.top = '-1000px';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      const copied = document.execCommand('copy');
      area.remove();
      if (copied) resolve();
      else reject(new Error('复制失败'));
    });
  }

  function flashCopy(label) {
    window.clearTimeout(copyTimer);
    ui.copyId.textContent = label;
    ui.copyId.classList.toggle('copied', label === '已复制');
    copyTimer = window.setTimeout(resetCopyButton, 1200);
  }

  function resetCopyButton() {
    window.clearTimeout(copyTimer);
    copyTimer = 0;
    ui.copyId.textContent = '复制 ID';
    ui.copyId.classList.remove('copied');
  }

  function buildStage(block) {
    if (state.mesh) {
      scene.remove(state.mesh);
      state.mesh.geometry.dispose();
      state.mesh = null;
    }
    const geometry = makeGeometry(block);
    const mesh = new THREE.Mesh(geometry, block.transparent ? state.blend : state.cutout);
    mesh.renderOrder = block.transparent ? 2 : 1;
    state.mesh = mesh;
    scene.add(mesh);
    frameBlock(geometry, block);
  }

  function shadeToLinear(value) {
    // The data's shade factors are sRGB multipliers (1.0 top, 0.8 side, …).
    // Vertex colors are linear in modern three.js, so convert before upload.
    return value <= 0.04045 ? value / 12.92 : Math.pow((value + 0.055) / 1.055, 2.4);
  }

  function makeGeometry(block) {
    const geometry = new THREE.BufferGeometry();
    const positions = new Float32Array(block.positions.length);
    for (let i = 0; i < positions.length; i += 1) {
      positions[i] = block.positions[i] / 16;
    }
    geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
    geometry.setAttribute('uv', new THREE.Float32BufferAttribute(block.uvs, 2));

    const faces = block.shades.length;
    const colors = new Float32Array(faces * 4 * 3);
    for (let face = 0; face < faces; face += 1) {
      const shade = shadeToLinear(block.shades[face]);
      for (let vertex = 0; vertex < 4; vertex += 1) {
        const offset = (face * 4 + vertex) * 3;
        colors[offset] = shade;
        colors[offset + 1] = shade;
        colors[offset + 2] = shade;
      }
    }
    geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3));

    const indices = new Uint16Array(faces * 6);
    for (let face = 0; face < faces; face += 1) {
      const base = face * 4;
      const offset = face * 6;
      indices[offset] = base;
      indices[offset + 1] = base + 1;
      indices[offset + 2] = base + 2;
      indices[offset + 3] = base;
      indices[offset + 4] = base + 2;
      indices[offset + 5] = base + 3;
    }
    geometry.setIndex(new THREE.BufferAttribute(indices, 1));
    geometry.computeBoundingBox();
    geometry.computeBoundingSphere();
    return geometry;
  }

  function frameBlock(geometry, block) {
    const box = geometry.boundingBox;
    if (!box) return;
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const scale = Math.max(1, size.x, size.y, size.z);
    const longest = Math.max(size.x, size.z);
    const flat = size.y < longest * 0.32;
    const thin = !flat && Math.min(size.x, size.z) < longest * 0.18 && size.y > 0.45;
    const target = new THREE.Vector3(center.x, Math.max(center.y, 0.28 * scale), center.z);

    const factor = flat ? 2.45 : thin ? 3.15 : 3.7;
    const distance = scale * factor + (flat ? 0.5 : 0.6);
    const offset = new THREE.Vector3(1.6, 1.25, 2.35).normalize().multiplyScalar(distance);
    camera.position.copy(target).add(offset);
    controls.target.copy(target);
    controls.minDistance = Math.max(1.0, scale * 1.2);
    controls.maxDistance = Math.max(8, scale * 8);
    controls.update();

    state.shadow.visible = true;
    state.shadow.position.set(center.x, 0.002, center.z);
    state.shadow.scale.setScalar(Math.max(1.25, Math.max(size.x, size.z) * 1.9));

    if (block.transparent) {
      state.mesh.renderOrder = 2;
    }
  }

  function setLoading(visible, message, error) {
    ui.loading.classList.toggle('visible', visible);
    ui.loading.classList.toggle('error', Boolean(error));
    if (message) ui.loading.textContent = message;
  }
})();
