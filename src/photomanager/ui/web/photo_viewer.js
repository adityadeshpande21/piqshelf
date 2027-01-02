// One photo, as large as the window allows. Arrow keys go to the next one, double-click zooms in.
export default {
  template: `
    <div class="pm-viewer" role="dialog" aria-modal="true" aria-label="Photo" ref="root" tabindex="-1">
      <div class="pm-stage" ref="stage" :class="{ zoomed }" @dblclick="zoom">
        <img v-if="photo && photo.ver" class="pm-soft" :src="base + '/thumb/' + photo.id + '?v=' + photo.ver" :style="size" alt="">
        <img v-if="photo" ref="big" :key="photo.id" :src="base + '/photo/' + photo.id + '?v=' + photo.ver" :style="size" :class="{ ready }"
             alt="" draggable="false" @load="ready = true" @error="ready = false">
        <p v-if="gone" class="pm-gone">This photo can't be opened right now. Is its drive connected?</p>
        <button v-show="at > 0" class="pm-go left" aria-label="Previous photo" @click="go(-1)"><i class="q-icon notranslate material-icons">chevron_left</i></button>
        <button v-show="at < total - 1" class="pm-go right" aria-label="Next photo" @click="go(1)"><i class="q-icon notranslate material-icons">chevron_right</i></button>
      </div>
      <aside class="pm-about"><slot></slot></aside>
    </div>`,
  props: { base: String, view: String, index: Number, total: Number },
  data: () => ({ at: 0, photo: null, ready: false, zoomed: false, gone: false, box: [1, 1] }),
  computed: {
    size() {
      if (!this.photo) return {};
      const r = this.photo.ratio, [w, h] = this.box;
      if (this.zoomed) return { width: Math.max(this.photo.w || 0, w * 2) + 'px', height: 'auto' };
      const width = Math.min(w, h * r);
      return { width: width + 'px', height: width / r + 'px' };
    },
  },
  mounted() {
    this.before = document.activeElement;
    this.at = this.index;
    this.keys = e => {
      if (e.target.closest('input, textarea, [contenteditable]') || document.querySelector('.q-dialog')) return;
      const act = { ArrowLeft: () => this.go(-1), ArrowRight: () => this.go(1), Escape: () => this.$emit('close'),
                    f: () => this.$emit('favorite'), ' ': () => this.zoom() }[e.key];
      if (act && !e.metaKey && !e.ctrlKey) { e.preventDefault(); act(); }
    };
    window.addEventListener('keydown', this.keys);
    this.sizes = new ResizeObserver(() => { const s = this.$refs.stage; if (s && !this.zoomed) this.box = [s.clientWidth - 32, s.clientHeight - 32]; });
    this.sizes.observe(this.$refs.stage);
    this.$refs.root.focus();
    this.show();
  },
  beforeUnmount() {
    window.removeEventListener('keydown', this.keys);
    this.sizes.disconnect();
    if (this.before && this.before.focus) this.before.focus({ preventScroll: true });
  },
  methods: {
    async ask(index) {
      if (index < 0 || index >= this.total) return null;
      const got = await fetch(`${this.base}/at/${this.view}/${index}`);
      return got.ok ? got.json() : null;
    },
    async show() {
      const at = this.at, photo = await this.ask(at);
      if (at !== this.at) return;
      this.ready = this.zoomed = false;
      this.photo = photo;
      this.gone = !photo || photo.away;
      if (photo) this.$emit('show', { id: photo.id, index: at });
      for (const n of [at + 1, at - 1]) this.ask(n).then(p => { if (p) new Image().src = `${this.base}/photo/${p.id}?v=${p.ver}`; });
    },
    go(step) {
      const next = this.at + step;
      if (next >= 0 && next < this.total) { this.at = next; this.show(); }
    },
    zoom() {
      this.zoomed = !this.zoomed;
      this.$nextTick(() => {
        const s = this.$refs.stage;
        s.scrollLeft = (s.scrollWidth - s.clientWidth) / 2;
        s.scrollTop = (s.scrollHeight - s.clientHeight) / 2;
      });
    },
  },
};
