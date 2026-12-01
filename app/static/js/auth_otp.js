let otpChallenge = null;

async function passwordOrOtpLogin(email, password, button) {
  const otp = document.getElementById('login-otp');
  const res = await fetch(otpChallenge ? '/api/auth/login/otp' : '/api/auth/login', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(otpChallenge ? {otp_token: otpChallenge, code: otp.value} : {email, password})
  });
  const data = await res.json();
  if (!res.ok) {
    if (otpChallenge && res.status === 429) resetOtpLogin();
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Vui lòng kiểm tra thông tin đăng nhập.');
  }
  if (!data.otp_required) return data;
  otpChallenge = data.otp_token;
  document.getElementById('password').value = '';
  for (const id of ['email', 'password']) document.getElementById(id).disabled = true;
  document.getElementById('login-otp-step').hidden = false;
  otp.disabled = false;
  otp.focus();
  button.disabled = false;
  button.textContent = 'Xác thực mã OTP';
  return null;
}

function resetOtpLogin() {
  otpChallenge = null;
  document.getElementById('login-otp-step').hidden = true;
  const otp = document.getElementById('login-otp');
  otp.disabled = true;
  otp.value = '';
  for (const id of ['email', 'password']) document.getElementById(id).disabled = false;
  document.getElementById('submit-btn').textContent = 'Đăng nhập';
}
