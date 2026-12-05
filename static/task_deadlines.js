const deadlineFormatter = new Intl.DateTimeFormat(undefined, {
  year: 'numeric', month: 'short', day: 'numeric',
  hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
});

document.querySelectorAll('time[data-local-deadline]').forEach((element) => {
  const deadline = new Date(element.dateTime);
  if (Number.isFinite(deadline.getTime())) {
    element.textContent = deadlineFormatter.format(deadline);
  }
});
