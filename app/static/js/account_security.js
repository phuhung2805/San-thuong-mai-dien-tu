async function featureRequest(path, {token, method = 'GET', body} = {}) {
  const headers = token ? {Authorization: `Bearer ${token}`} : {};
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }
  const res = await fetch(path, {method, headers, body});
  if (res.status === 204) return null;
  const data = await res.json();
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Vui lòng kiểm tra dữ liệu đã nhập.');
  return data;
}

function featureDialog(title) {
  const dialog = document.createElement('dialog');
  dialog.className = 'm-auto w-[min(94vw,42rem)] max-h-[85vh] overflow-auto rounded-xl bg-white p-5 text-slate-900 shadow-xl backdrop:bg-slate-900/60';
  const heading = document.createElement('h2');
  heading.textContent = title;
  heading.className = 'text-lg font-bold mb-4';
  const close = document.createElement('button');
  close.textContent = 'Đóng';
  close.className = 'float-right text-sm underline';
  close.onclick = () => dialog.close();
  dialog.append(close, heading);
  const content = document.createElement('div');
  dialog.append(content);
  dialog.addEventListener('close', () => dialog.remove(), {once: true});
  document.body.append(dialog);
  dialog.showModal();
  return content;
}

async function openAccountSecurity(prefix) {
  const token = localStorage.getItem(`${prefix}_token`);
  const body = featureDialog('Xác thực hai bước');
  try {
    const user = await featureRequest('/api/auth/me', {token});
    body.innerHTML = `
      <p class="mb-3">${user.totp_enabled ? 'Xác thực hai bước đang bật.' : 'Xác thực hai bước đang tắt.'}</p>
      <button type="button" class="border rounded px-3 py-1" ${user.totp_enabled ? 'hidden' : ''}>Thiết lập bằng ứng dụng xác thực</button>
      <form class="space-y-3 mt-3" ${user.totp_enabled ? '' : 'hidden'}>
        <img hidden width="170" height="170" alt="Mã QR thiết lập ứng dụng xác thực">
        <p class="break-all text-sm" data-secret></p>
        ${user.totp_enabled ? '<label class="block">Mật khẩu <input class="border p-1" type="password" name="password" required autocomplete="current-password"></label>' : ''}
        <label class="block">Mã 6 chữ số <input class="border p-1" name="code" required inputmode="numeric" pattern="[0-9]{6}" autocomplete="one-time-code"></label>
        <button class="border rounded px-3 py-1 bg-slate-100">${user.totp_enabled ? 'Tắt xác thực hai bước' : 'Bật xác thực hai bước'}</button>
      </form><p role="status" class="mt-2 text-sm"></p>`;
    const [setup, submit] = body.querySelectorAll('button');
    const form = body.querySelector('form');
    const status = body.querySelector('[role=status]');
    setup.onclick = async () => {
      setup.disabled = true;
      try {
        const info = await featureRequest('/api/auth/2fa/setup', {token, method: 'POST'});
        const qr = body.querySelector('img');
        qr.src = info.qr_image;
        qr.hidden = false;
        body.querySelector('[data-secret]').textContent = `Khóa thiết lập: ${info.secret}`;
        form.hidden = false;
        setup.hidden = true;
        status.textContent = '';
      } catch (err) {
        status.textContent = err.message;
        setup.disabled = false;
      }
    };
    form.onsubmit = async event => {
      event.preventDefault();
      submit.disabled = true;
      try {
        const action = user.totp_enabled ? 'disable' : 'confirm';
        const data = await featureRequest(`/api/auth/2fa/${action}`, {
          token, method: 'POST', body: Object.fromEntries(new FormData(form))
        });
        localStorage.setItem(`${prefix}_token`, data.access_token);
        localStorage.setItem(`${prefix}_user`, JSON.stringify(data));
        location.reload();
      } catch (err) {
        status.textContent = err.message;
        submit.disabled = false;
      }
    };
  } catch (err) {
    body.textContent = err.message;
  }
}
