function calendar(element) {
  const locale = element.lang || 'en-IN';
  const pad = number => String(number).padStart(2, '0');
  const dateKey = date => [String(date.getFullYear()).padStart(4, '0'), pad(date.getMonth() + 1), pad(date.getDate())].join('-');
  const parse = value => new Date(value + 'T12:00:00');
  const shift = (date, days) => new Date(date.getFullYear(), date.getMonth(), date.getDate() + days, 12);
  const format = (date, options) => new Intl.DateTimeFormat(locale, options).format(date);
  const today = dateKey(new Date());
  const query = new URLSearchParams(location.search).get('month');
  const month = query?.match(/^([1-9]\d{3})-(0?[1-9]|1[0-2])$/);
  const initial = month ? month[1] + '-' + pad(month[2]) + '-01' : today;
  const initialDate = parse(initial);
  const ranges = { morning: [0, 12], evening: [12, 24], full: [0, 24] };
  let request = 0;

  return {
    view: 'month',
    date: initial,
    today,
    y: initialDate.getFullYear(),
    m: initialDate.getMonth(),
    hall: '',
    statusFilter: '',
    halls: [],
    bookings: [],
    blockedDates: [],
    loading: true,
    failed: false,
    hours: Array.from({length: 24}, (_, index) => pad(index) + ':00'),
    weekdays: Array.from({length: 7}, (_, index) => format(new Date(2023, 0, index + 1), {weekday: 'short'})),
    monthNames: Array.from({length: 12}, (_, index) => format(new Date(2023, index, 1), {month: 'long'})),
    get years() {
      const startYear = Math.min(2015, this.y);
      const endYear = Math.max(2045, this.y);
      return Array.from({length: endYear - startYear + 1}, (_, index) => startYear + index);
    },
    get days() {
      const date = parse(this.date);
      const start = this.view === 'week' ? shift(date, -date.getDay()) : date;
      return Array.from({length: this.view === 'week' ? 7 : 1}, (_, index) => dateKey(shift(start, index)));
    },
    get title() {
      if (this.view === 'day') return this.label(this.date);
      if (this.view === 'month') return format(parse(this.date), {month: 'long', year: 'numeric'});
      const formatter = new Intl.DateTimeFormat(locale, {month: 'short', day: 'numeric', year: 'numeric'});
      return formatter.formatRange(parse(this.days[0]), parse(this.days[6]));
    },
    get cells() {
      const date = parse(this.date);
      const first = new Date(date.getFullYear(), date.getMonth(), 1, 12);
      const start = shift(first, -first.getDay());
      return Array.from({length: 42}, (_, index) => {
        const day = shift(start, index);
        const key = dateKey(day);
        const current = day.getMonth() === first.getMonth();
        return {key, current, number: day.getDate(), items: current ? this.itemsOn(key) : []};
      });
    },
    get hallOptions() {
      const halls = new Map(this.halls.map(hall => [hall.id, hall]));
      for (const booking of this.bookings) {
        if (!halls.has(booking.hall_id)) {
          halls.set(booking.hall_id, {id: booking.hall_id, name: booking.hall, colour: booking.colour});
        }
      }
      for (const blk of this.blockedDates) {
        if (!halls.has(blk.hall_id)) {
          halls.set(blk.hall_id, {id: blk.hall_id, name: blk.hall, colour: blk.colour});
        }
      }
      return [...halls.values()];
    },
    get selectedBookings() { return this.on(this.date); },
    get selectedBlocked() { return this.blockedOn(this.date); },
    get newUrl() {
      return element.dataset.newUrl + '?date=' + this.date + (this.hall ? '&hall=' + encodeURIComponent(this.hall) : '');
    },
    label(key) { return format(parse(key), {dateStyle: 'full'}); },
    shortLabel(key) { return format(parse(key), {weekday: 'short', month: 'short', day: 'numeric'}); },
    bookingUrl(booking) { return element.dataset.bookingBase + encodeURIComponent(booking.id) + '/'; },
    matchesHall(item) {
      return !this.hall || String(item.hall_id) === String(this.hall);
    },
    matchesStatus(item) {
      if (!this.statusFilter) return true;
      if (this.statusFilter === 'approved') {
        return ['confirmed', 'completed', 'tentative'].includes(item.status);
      }
      return item.status === this.statusFilter;
    },
    on(key) {
      return this.bookings
        .filter(booking => booking.start <= key && booking.end >= key && this.matchesHall(booking) && this.matchesStatus(booking))
        .map(booking => ({...booking, kind: 'booking', keyId: 'b-' + booking.id}));
    },
    blockedOn(key) {
      if (this.statusFilter && this.statusFilter !== 'blocked') return [];
      return this.blockedDates
        .filter(blk => blk.start <= key && blk.end >= key && this.matchesHall(blk))
        .map(blk => ({...blk, kind: 'blocked', title: blk.reason || blk.status_label, keyId: 'blk-' + blk.id}));
    },
    itemsOn(key) {
      return [...this.blockedOn(key), ...this.on(key)];
    },
    statusClass(item) {
      if (item.status === 'blocked') return 'bc-status-blocked';
      if (item.status === 'pending') return 'bc-status-pending';
      if (item.status === 'rejected') return 'bc-status-rejected';
      return 'bc-status-approved';
    },
    chipLabel(item) {
      if (item.kind === 'blocked') return item.hall + ' · ' + item.status_label;
      return (item.booking_code ? item.booking_code + ' · ' : '') + item.hall + ' · ' + item.slot_label;
    },
    eventStyle(item) {
      const colour = /^#[\da-f]{6}$/i.test(item.colour) ? item.colour : 'var(--hb-olive)';
      return '--event-colour:' + colour;
    },
    timeline(key) {
      const laneEnds = [];
      const combined = [
        ...this.blockedOn(key),
        ...this.on(key).filter(b => b.status !== 'rejected' || this.statusFilter === 'rejected'),
      ];
      const events = combined
        .filter(item => Object.hasOwn(ranges, item.slot))
        .map(item => ({...item, range: ranges[item.slot]}))
        .sort((left, right) => left.range[0] - right.range[0] || right.range[1] - left.range[1]);
      for (const event of events) {
        let lane = laneEnds.findIndex(end => end <= event.range[0]);
        if (lane === -1) lane = laneEnds.length;
        event.lane = lane;
        laneEnds[lane] = event.range[1];
      }
      return events.map(event => ({
        ...event,
        style: this.eventStyle(event) + ';grid-column:' + (event.lane + 1) +
          ';grid-row:' + (event.range[0] + 1) + '/' + (event.range[1] + 1),
      }));
    },
    syncMonthYear() {
      const d = parse(this.date);
      this.y = d.getFullYear();
      this.m = d.getMonth();
    },
    choose(key) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(key) || !Number.isFinite(+parse(key))) return;
      const previousMonth = this.date.slice(0, 7);
      this.date = key;
      this.syncMonthYear();
      if (this.view !== 'month' || previousMonth !== key.slice(0, 7)) this.load();
    },
    jump() {
      const current = parse(this.date);
      const lastDay = new Date(Number(this.y), Number(this.m) + 1, 0).getDate();
      const target = new Date(Number(this.y), Number(this.m), Math.min(current.getDate(), lastDay), 12);
      this.choose(dateKey(target));
    },
    goToday() {
      this.choose(this.today);
    },
    setView(view) {
      if (this.view === view) return;
      this.view = view;
      this.load();
    },
    openDay(key) {
      this.view = 'day';
      this.date = key;
      this.syncMonthYear();
      this.load();
      this.$nextTick(() => this.$refs.heading.focus());
    },
    go(direction) {
      const date = parse(this.date);
      if (this.view === 'month') {
        const target = new Date(date.getFullYear(), date.getMonth() + direction, 1, 12);
        const last = new Date(target.getFullYear(), target.getMonth() + 1, 0).getDate();
        target.setDate(Math.min(date.getDate(), last));
        this.choose(dateKey(target));
      } else {
        this.choose(dateKey(shift(date, direction * (this.view === 'week' ? 7 : 1))));
      }
    },
    async load() {
      const current = ++request;
      const keys = this.view === 'month' ? [this.date] : this.days;
      const months = [...new Set(keys.map(key => key.slice(0, 7)))];
      this.loading = true;
      this.failed = false;
      try {
        const results = await Promise.all(months.map(async month => {
          const response = await fetch(
            element.dataset.calendarUrl + '?month=' + month + '&include_rejected=1',
            {credentials: 'same-origin'}
          );
          if (!response.ok) throw new Error('Calendar request failed');
          return response.json();
        }));
        if (current !== request) return;
        this.bookings = [...new Map(results.flatMap(result => result.bookings || []).map(booking => [booking.id, booking])).values()];
        this.blockedDates = [...new Map(results.flatMap(result => result.blocked_dates || []).map(blk => [blk.id, blk])).values()];
        this.halls = [...new Map([...this.halls, ...results.flatMap(result => result.halls || [])].map(hall => [hall.id, hall])).values()];
      } catch {
        if (current === request) {
          this.bookings = [];
          this.blockedDates = [];
          this.failed = true;
        }
      } finally {
        if (current === request) this.loading = false;
      }
    },
  };
}
