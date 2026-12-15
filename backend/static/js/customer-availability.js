function customerAvailability(el) {
  const apiUrl = el.dataset.apiUrl;
  const bookBaseUrl = el.dataset.bookUrl;
  const todayIso = el.dataset.today || new Date().toISOString().slice(0, 10);
  const metaNode = document.getElementById('cp-halls-meta');
  const initialNode = document.getElementById('cp-initial-result');
  let hallsMeta = {};
  let initialResult = null;
  try {
    hallsMeta = metaNode ? JSON.parse(metaNode.textContent) : {};
  } catch {
    hallsMeta = {};
  }
  try {
    initialResult = initialNode ? JSON.parse(initialNode.textContent) : null;
  } catch {
    initialResult = null;
  }

  return {
    hall: initialResult?.hall?.id ? String(initialResult.hall.id) : (el.dataset.initialHall || ''),
    date: initialResult?.event_date || el.dataset.initialDate || '',
    startTime: initialResult?.start_time || el.dataset.initialStart || '09:00',
    endTime: initialResult?.end_time || el.dataset.initialEnd || '21:00',
    loading: false,
    clientError: '',
    result: initialResult,
    todayIso,
    presets: [
      { key: 'morning', label: el.dataset.labelMorning || 'Morning (06:00–12:00)', start: '06:00', end: '12:00' },
      { key: 'evening', label: el.dataset.labelEvening || 'Evening (14:00–22:00)', start: '14:00', end: '22:00' },
      { key: 'full', label: el.dataset.labelFull || 'Full Day (08:00–22:00)', start: '08:00', end: '22:00' },
    ],
    get selectedHall() {
      return this.hall ? hallsMeta[String(this.hall)] || null : null;
    },
    get activePreset() {
      const hit = this.presets.find(p => p.start === this.startTime && p.end === this.endTime);
      return hit ? hit.key : '';
    },
    get derivedBookUrl() {
      if (!this.result || !this.result.available) return '';
      if (this.result.book_url) return this.result.book_url;
      const params = new URLSearchParams({
        hall: String(this.hall),
        date: this.date,
        start_time: this.startTime,
        end_time: this.endTime,
      });
      return bookBaseUrl + '?' + params.toString();
    },
    applyPreset(preset) {
      this.startTime = preset.start;
      this.endTime = preset.end;
      this.clientError = '';
    },
    useSlotOption(slotCode) {
      const target = this.presets.find(p => p.key === slotCode);
      if (target) {
        this.applyPreset(target);
        this.search();
      }
    },
    validateInputs() {
      this.clientError = '';
      if (!this.hall) {
        this.clientError = el.dataset.errHall || 'Please select a hall.';
        return false;
      }
      if (!this.date) {
        this.clientError = el.dataset.errDate || 'Please select an event date.';
        return false;
      }
      if (this.date < this.todayIso) {
        this.clientError = el.dataset.errPast || 'Past dates cannot be booked. Please select today or a future date.';
        return false;
      }
      if (!this.startTime || !this.endTime || this.endTime <= this.startTime) {
        this.clientError = el.dataset.errTime || 'End time must be later than start time.';
        return false;
      }
      return true;
    },
    async search() {
      if (!this.validateInputs()) {
        this.result = null;
        return;
      }
      const params = new URLSearchParams({
        hall: String(this.hall),
        date: this.date,
        start_time: this.startTime,
        end_time: this.endTime,
      });
      this.loading = true;
      this.clientError = '';
      try {
        const resp = await fetch(apiUrl + '?' + params.toString(), {
          credentials: 'same-origin',
          headers: { Accept: 'application/json' },
        });
        const payload = await resp.json();
        if (!resp.ok) {
          const details = payload?.error?.details;
          if (details && typeof details === 'object') {
            const firstKey = Object.keys(details)[0];
            const firstVal = details[firstKey];
            this.clientError = Array.isArray(firstVal) ? String(firstVal[0]) : String(firstVal);
          } else {
            this.clientError = payload?.error?.message || el.dataset.errGeneric || 'Unable to check availability.';
          }
          this.result = null;
          return;
        }
        this.result = payload;
        if (window.history && window.history.replaceState) {
          window.history.replaceState({}, '', '?' + params.toString());
        }
      } catch {
        this.clientError = el.dataset.errGeneric || 'Unable to check availability. Please try again.';
        this.result = null;
      } finally {
        this.loading = false;
      }
    },
  };
}
