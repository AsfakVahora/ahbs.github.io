const form = document.querySelector('form');
const date = form.elements.date;
const slot = form.elements.slot;
const summary = document.querySelector('#summary');
const halls = document.querySelector('#halls');
const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date());
date.min = today;
date.value = today;

function showAvailability(schedule) {
  const day = date.value;
  const period = slot.value;
  const label = new Intl.DateTimeFormat('en-IN', { dateStyle: 'long' }).format(new Date(day + 'T12:00:00'));
  summary.textContent = label + ' · ' + slot.selectedOptions[0].textContent;
  halls.replaceChildren();
  for (const hall of schedule.halls) {
    const busy = schedule.blocks.some(([id, start, end, bookedSlot]) =>
      id === hall.id && start <= day && day <= end &&
      (period === 'full' || bookedSlot === 'full' || bookedSlot === period)
    );
    const card = document.createElement('article');
    card.className = 'studio-card';
    const title = document.createElement('h3');
    title.textContent = hall.name;
    const capacity = document.createElement('p');
    capacity.textContent = hall.capacity + ' guests';
    const status = document.createElement('span');
    status.className = busy ? 'studio-pill' : 'studio-pill olive';
    status.textContent = busy ? 'Unavailable' : 'Available';
    card.append(title, capacity, status);
    halls.append(card);
  }
}

async function init() {
  const button = form.querySelector('button');
  button.disabled = true;
  try {
    const response = await fetch('schedule.json');
    if (!response.ok) throw new Error('Schedule unavailable');
    const schedule = await response.json();
    date.max = schedule.through;
    form.addEventListener('submit', event => {
      event.preventDefault();
      showAvailability(schedule);
    });
    form.addEventListener('input', () => {
      summary.textContent = '';
      halls.replaceChildren();
    });
    button.disabled = false;
    if (form.checkValidity()) showAvailability(schedule);
    else summary.textContent = 'Choose a date within the sample calendar.';
  } catch {
    summary.textContent = 'Unable to load the sample calendar. Refresh to retry.';
  }
}

init();
