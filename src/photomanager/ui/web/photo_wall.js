// Every photo of a page, in rows that fill the width and never crop a picture. Only what is near
// the window is fetched and drawn, so a million photos scroll like a hundred.
const PAGE = 90, GAP = 6, HEAD = 46, GUESS = 1.35;
// No browser draws anything taller than about 33 million pixels, and a million photos are. So
// the wall is at most this tall, and `shift` says which part of the whole it shows.
const TALLEST = 24e6;

function fitRows(photos, width, target, last) {
  const rows = [];
  let row = [], sum = 0;
  const heightOf = (n, s) => (width - GAP * (n - 1)) / s;
  for (const p of photos) {
    row.push(p);
    sum += p[1];
    if (heightOf(row.length, sum) <= target) {
      rows.push([row, sum, heightOf(row.length, sum)]);
      row = [];
      sum = 0;
    }
  }
  if (row.length) {
    const h = heightOf(row.length, sum), before = rows[rows.length - 1];
    if (!last && h > target * 1.5 && before) {
      const all = before[0].concat(row), s = before[1] + sum;
      rows[rows.length - 1] = [all, s, heightOf(all.length, s)];
    } else rows.push([row, sum, last ? Math.min(h, target) : Math.min(h, target * 1.5)]);
  }
  let top = 0;
  const tiles = [];
  for (const [items, , h] of rows) {
    let left = 0;
    for (const p of items) {
      tiles.push({ p, left, top, width: p[1] * h, height: h });
      left += p[1] * h + GAP;
    }
    top += h + GAP;
  }
  return { tiles, height: top };
}

export default {
  template: `
    <div class="pm-wall" ref="root" :style="{ height: height + 'px' }" :class="{ choosing, everything: all }">
      <nav v-if="years.length > 1" class="pm-years" ref="years" aria-label="Years">
        <button v-for="y in years" :key="y.year" :class="{ here: y.year === hereYear }"
                :style="{ top: y.at + '%' }" @click="jump(y.section)">{{ y.year }}</button>
      </nav>
      <template v-for="b in near" :key="b.first">
        <div v-if="b.head" class="pm-month" :style="{ top: b.top - shift + 'px' }">
          <h3>{{ b.label }}</h3><span>{{ b.sectionCount.toLocaleString() }}</span>
          <button v-if="selectable" class="pm-tick" :class="{ on: sectionOn(b) }" :aria-label="'Select ' + b.label"
                  @click="toggleSection(b)"><i class="q-icon notranslate material-icons">check</i></button>
        </div>
        <template v-if="b.tiles">
          <div v-for="(t, n) in b.tiles" :key="t.p[0]" class="pm-ph" :class="{ on: picked.has(t.p[0]) }"
               :style="{ top: b.top - shift + b.head + t.top + 'px', left: t.left + 'px', width: t.width + 'px', height: t.height + 'px' }"
               tabindex="0" role="button" :aria-label="'Photo ' + (b.first + n + 1)" :aria-pressed="choosing ? picked.has(t.p[0]) : null"
               @click="press($event, b.first + n, t.p[0])" @keydown.enter="open(b.first + n, t.p[0])"
               @keydown.space.prevent="tick(b.first + n, t.p[0], $event.shiftKey)">
            <img v-if="t.p[3]" :src="base + '/thumb/' + t.p[0] + '?v=' + t.p[3]" alt="" draggable="false" decoding="async"
                 @error="$event.target.style.visibility = 'hidden'">
            <button v-if="selectable" class="pm-tick" :class="{ on: picked.has(t.p[0]) }" tabindex="-1" aria-label="Select"
                    @click.stop="tick(b.first + n, t.p[0], $event.shiftKey)"><i class="q-icon notranslate material-icons">check</i></button>
            <i v-if="t.p[2]" class="pm-heart q-icon notranslate material-icons">favorite</i>
          </div>
        </template>
        <div v-else class="pm-ph-wait" :style="{ top: b.top - shift + b.head + 'px', height: b.height - b.head - GAP + 'px' }"></div>
      </template>
    </div>`,
  props: {
    view: String, sections: Array, base: String, rowHeight: Number,
    selectable: { type: Boolean, default: true }, all: Boolean,
  },
  data: () => ({ height: 0, shift: 0, near: [], years: [], hereYear: null, choosing: false, GAP }),
  created() {
    this.picked = new Set();
    this.anchor = null;
    this.blocks = [];
    this.waiting = new Set();
    this.list = [];  // the blocks near the window; `near` is the copy that is drawn
  },
  mounted() {
    this.scroller = this.$refs.root.closest('.pm-scroll') || document.scrollingElement;
    this.onScroll = () => {
      if (!this.frame) this.frame = requestAnimationFrame(() => { this.frame = 0; this.look(); });
    };
    this.scroller.addEventListener('scroll', this.onScroll, { passive: true });
    this.sizes = new ResizeObserver(() => {
      const w = this.room();
      if (w && Math.abs(w - this.width) > 1) this.reflow(true);
    });
    this.sizes.observe(this.$refs.root);
    this.build();
  },
  beforeUnmount() {
    this.scroller.removeEventListener('scroll', this.onScroll);
    this.sizes.disconnect();
  },
  watch: {
    view() { this.build(); },
    rowHeight() { this.reflow(true); },
  },
  methods: {
    room() { return this.$refs.root ? this.$refs.root.clientWidth - (this.dated() ? 52 : 0) : 0; },
    dated() { return (this.sections || []).length > 1; },

    build() {
      const before = new Map(this.blocks.filter(b => b.photos).map(b => [`${b.section}:${b.offset}:${b.count}`, b.photos]));
      const blocks = [];
      let first = 0;
      for (const [section, label, count] of this.sections || []) {
        for (let offset = 0; offset < count; offset += PAGE) {
          const n = Math.min(PAGE, count - offset);
          blocks.push({
            section, label, offset, count: n, first: first + offset, sectionCount: count, sectionFirst: first,
            head: offset === 0 && label ? HEAD : 0, last: offset + n >= count, photos: null, tiles: null, top: 0, height: 0,
            old: before.get(`${section}:${offset}:${n}`) || null,
          });
        }
        first += count;
      }
      this.blocks = blocks;
      this.total = first;
      if (this.all) this.selectAll();
      this.reflow(false);
    },

    measure(b) {
      if (b.photos) {
        const fit = fitRows(b.photos, this.width, this.rowHeight, b.last);
        b.tiles = fit.tiles;
        b.height = b.head + fit.height;
      } else {
        const rows = Math.max(1, Math.round((b.count * (GUESS * this.rowHeight + GAP)) / Math.max(1, this.width)));
        b.tiles = null;
        b.height = b.head + rows * (this.rowHeight + GAP);
      }
    },
    place() {
      let top = 0;
      for (const b of this.blocks) { b.top = top; top += b.height + (b.last ? 14 : 0); }
      this.whole = top;
      this.height = Math.min(top, TALLEST);
      this.shift = Math.max(0, Math.min(this.shift, top - this.height));
      const years = [];
      for (const b of this.blocks) {
        const year = /^\d{4}/.test(b.section) ? b.section.slice(0, 4) : 'No date';
        if (!b.offset && this.dated() && (!years.length || years[years.length - 1].year !== year))
          years.push({ year, section: b.section, at: (100 * b.top) / Math.max(1, top) });
      }
      // Labels that would overlap give way to the one before.
      const room = 100 * 20 / Math.max(200, this.scroller.clientHeight - 190);
      this.years = years.filter((y, i, a) => { y.ok = !i || y.at - a.prev >= room; if (y.ok) a.prev = y.at; return y.ok; });
    },
    reflow(keep) {
      const above = this.viewTop();
      const held = keep && this.blocks.find(b => b.top + b.height > above);
      const part = held && held.height ? (above - held.top) / held.height : 0;
      this.width = this.room();
      if (!this.width) return;
      for (const b of this.blocks) this.measure(b);
      this.place();
      if (held && above > 0) this.$nextTick(() => this.scrollToView(held.top + part * held.height));
      this.look();
    },
    drawnTop() {  // how far the wall itself has been scrolled
      if (!this.$refs.root) return 0;
      const box = this.scroller === document.scrollingElement ? 0 : this.scroller.getBoundingClientRect().top;
      return box - this.$refs.root.getBoundingClientRect().top;
    },
    viewTop() { return this.drawnTop() + this.shift; },
    // Shows another part of a wall that is too tall, without anything seeming to move.
    slide() {
      const most = this.whole - this.height, at = this.drawnTop(), tall = this.scroller.clientHeight;
      if (most <= 0) return;
      let to = this.shift;
      if (at <= 0) to = 0;  // dragged to the very top, or to the very bottom
      else if (at + tall >= this.height - 2) to = most;
      else if (at < TALLEST * 0.15 || at > TALLEST * 0.85) to = Math.max(0, Math.min(most, this.shift + at - TALLEST / 2));
      else return;
      const by = to - this.shift;
      this.shift = to;
      if (by && at > 0 && at + tall < this.height - 2) this.scroller.scrollTop -= by;
    },
    scrollToView(top) {  // `top` counts from the top of the whole wall
      const most = Math.max(0, this.whole - this.height);
      if (most) this.shift = Math.max(0, Math.min(most, top - TALLEST / 2));
      this.scroller.scrollTop += top - this.viewTop();
    },

    look() {
      if (!this.$refs.root || !this.blocks.length) { this.list = this.near = []; return; }
      this.slide();
      const top = this.viewTop(), tall = this.scroller.clientHeight;
      let low = 0, high = this.blocks.length - 1;
      while (low < high) {  // the first block that reaches the window
        const mid = (low + high) >> 1;
        if (this.blocks[mid].top + this.blocks[mid].height < top - 500) low = mid + 1; else high = mid;
      }
      const near = [];
      for (let i = low; i < this.blocks.length && this.blocks[i].top < top + tall + 900; i++) near.push(this.blocks[i]);
      this.list = near;
      this.near = near.slice();
      const here = near.find(b => b.top + b.height > top + 140) || near[0];
      this.hereYear = here ? (/^\d{4}/.test(here.section) ? here.section.slice(0, 4) : 'No date') : null;
      // Not at once, so that flying past years of photos doesn't ask for all of them.
      if (!this.soon) this.soon = setTimeout(() => { this.soon = 0; this.list.forEach(b => this.load(b)); }, 50);
      near.forEach(b => { if (b.old && !b.photos) { b.photos = b.old; this.load(b, true); } });
    },
    async load(b, again) {
      const key = `${this.view}/${b.first}`;
      if ((b.photos && !again) || this.waiting.has(key) || !this.list.includes(b)) return;
      this.waiting.add(key);
      try {
        const view = this.view;
        const got = await fetch(`${this.base}/wall/${view}/${b.section}?offset=${b.offset}&limit=${b.count}`);
        if (!got.ok || view !== this.view) return;
        const photos = await got.json();
        // The real height is only known now. What is in the window stays where it is.
        const at = this.viewTop(), before = b.height, above = b.top < at;
        b.photos = photos;
        b.old = null;
        this.measure(b);
        this.place();
        const off = at + (above ? b.height - before : 0) - this.viewTop();
        if (Math.abs(off) > 0.5) this.scroller.scrollTop += off;
        this.near = this.list.slice();
        this.look();
      } finally { this.waiting.delete(key); }
    },

    jump(section) {
      const b = this.blocks.find(x => x.section === section);
      if (b) { this.scrollToView(b.top - 118); this.look(); }
    },

    // ---- choosing ----
    press(e, index, id) {
      if (this.selectable && (this.choosing || e.metaKey || e.ctrlKey || e.shiftKey)) this.tick(index, id, e.shiftKey);
      else this.open(index, id);
    },
    open(index, id) { this.$emit('open', { index, id }); },
    async tick(index, id, range) {
      if (range && this.anchor !== null && this.anchor !== index) {
        const [a, z] = [this.anchor, index].sort((x, y) => x - y);
        (await this.idsOf(a, z)).forEach(i => this.picked.add(i));
      } else if (this.picked.has(id)) this.picked.delete(id);
      else this.picked.add(id);
      this.anchor = index;
      this.changed();
    },
    async idsOf(first, last) {
      const got = await fetch(`${this.base}/ids/${this.view}?first=${first}&last=${last}`);
      return got.ok ? got.json() : [];
    },
    sectionOn(b) { return b.photos && b.photos.every(p => this.picked.has(p[0])); },
    async toggleSection(b) {
      const on = this.sectionOn(b), ids = await this.idsOf(b.sectionFirst, b.sectionFirst + b.sectionCount - 1);
      ids.forEach(i => (on ? this.picked.delete(i) : this.picked.add(i)));
      this.changed();
    },
    async selectAll() {
      if (this.total) (await this.idsOf(0, this.total - 1)).forEach(i => this.picked.add(i));
      this.changed();
    },
    clear() { this.picked.clear(); this.anchor = null; this.changed(); },
    changed() {
      this.choosing = this.all || this.picked.size > 0;
      this.near = this.list.slice();
      this.$emit('pick', { ids: [...this.picked] });
    },
    mark(id, favorite) {
      for (const b of this.blocks) for (const p of b.photos || []) if (p[0] === id) p[2] = favorite ? 1 : 0;
      this.near = this.list.slice();
    },
  },
};
