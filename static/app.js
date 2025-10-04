// Admin Approve/Reject with optimistic UI + micro animations
addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-action]');
  if (!btn) return;
  const id = btn.dataset.id;
  const action = btn.dataset.action; // approve | reject
  btn.disabled = true;

  const row = document.querySelector('#row-' + id);
  row && row.classList.add('animate__animated','animate__pulse');

  try {
    const res = await fetch(`/admin/${id}/status`, {
      method:'POST',
      headers:{'Content-Type':'application/x-www-form-urlencoded'},
      body:`action=${action}`
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || 'Failed');

    const status = document.querySelector('#status-' + id);
    if (status) {
      status.textContent = data.status.charAt(0).toUpperCase() + data.status.slice(1);
      status.className = `badge badge-${data.status}`;
    }

    // disable both buttons after decision
    row.querySelectorAll('button[data-action]').forEach(b=> b.disabled = true);

  } catch (err) {
    alert('Error: ' + err.message);
    btn.disabled = false;
  } finally {
    row && row.classList.remove('animate__pulse');
  }
});
