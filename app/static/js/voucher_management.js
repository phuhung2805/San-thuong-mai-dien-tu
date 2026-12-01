const voucherFields = [
  ['code', 'Mã giảm giá', 'text'],
  ['value', 'Giá trị giảm (% hoặc ₫)', 'number'],
  ['max_discount', 'Giảm tối đa (₫)', 'number'],
  ['min_order_value', 'Đơn tối thiểu (₫)', 'number'],
  ['starts_at', 'Bắt đầu', 'datetime-local'],
  ['ends_at', 'Kết thúc', 'datetime-local'],
  ['usage_limit', 'Tổng lượt tối đa', 'number'],
  ['per_user_limit', 'Lượt tối đa mỗi người', 'number'],
];

function localDateInput(value) {
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

async function openVoucherManagement(token) {
  const content = featureDialog('Quản lý mã giảm giá');
  content.innerHTML = `
    <label class="block mb-3 text-sm">Chọn mã để sửa <select class="border rounded p-1"><option value="">Tạo mã mới</option></select></label>
    <form class="space-y-3">
      <label class="block text-sm">Loại giảm giá
        <select name="type" class="border rounded p-1"><option value="PERCENT">Phần trăm</option><option value="FIXED">Số tiền cố định</option></select>
      </label>
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
        ${voucherFields.map(([name, label, type]) => `<label class="text-sm">${label}
          <input name="${name}" type="${type}" class="w-full border rounded p-1"
            ${['max_discount', 'usage_limit'].includes(name) ? '' : 'required'}
            ${type === 'number' ? 'min="0" step="1"' : ''}></label>`).join('')}
      </div>
      <label class="block text-sm"><input type="checkbox" name="active"> Đang áp dụng</label>
      <button class="border rounded bg-slate-100 px-3 py-1">Lưu mã giảm giá</button>
      <p role="status" class="text-sm"></p>
    </form>`;
  const select = content.querySelector('select');
  const form = content.querySelector('form');
  const status = form.querySelector('[role=status]');
  const selectField = name => form.elements.namedItem(name);
  let rows = [];
  function fillForm() {
    const voucher = rows.find(row => String(row.id) === select.value);
    selectField('type').value = voucher?.type || 'PERCENT';
    selectField('active').checked = voucher?.active ?? true;
    for (const [name, , type] of voucherFields) {
      if (type === 'datetime-local') {
        const fallback = Date.now() + (name === 'ends_at' ? 7 * 86400000 : 0);
        selectField(name).value = localDateInput(voucher ? `${voucher[name]}Z` : fallback);
      } else {
        selectField(name).value = voucher?.[name] ?? ({min_order_value: 0, per_user_limit: 1}[name] ?? '');
      }
    }
  }
  async function reload(selected = '') {
    rows = await featureRequest('/api/vouchers/manage', {token});
    select.replaceChildren(new Option('Tạo mã mới', ''));
    for (const voucher of rows) select.add(new Option(`${voucher.code} · Đã dùng ${voucher.used_count}`, voucher.id));
    select.value = selected;
    fillForm();
  }
  select.onchange = fillForm;
  fillForm();
  try {
    await reload();
  } catch (err) {
    status.textContent = err.message;
  }
  form.onsubmit = async event => {
    event.preventDefault();
    const submit = form.querySelector('button');
    submit.disabled = true;
    const id = select.value;
    const body = {type: selectField('type').value, active: selectField('active').checked};
    for (const [name, , type] of voucherFields) {
      const value = selectField(name).value;
      body[name] = type === 'number' ? (value === '' ? null : Number(value))
        : type === 'datetime-local' ? new Date(value).toISOString() : value;
    }
    try {
      const saved = await featureRequest(`/api/vouchers/manage${id ? '/' + id : ''}`, {
        token, method: id ? 'PUT' : 'POST', body
      });
      await reload(saved.id);
      status.textContent = 'Đã lưu mã giảm giá.';
    } catch (err) {
      status.textContent = err.message;
    } finally {
      submit.disabled = false;
    }
  };
}
