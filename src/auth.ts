import {AuthenticationDetails, CognitoUser, CognitoUserPool, CognitoUserSession} from 'amazon-cognito-identity-js';

const REQUEST_TIMEOUT_MS = 25000;

const env = import.meta.env;
const userPoolId = env.VITE_USER_POOL_ID ?? '';
const clientId = env.VITE_USER_POOL_CLIENT_ID ?? '';

export const apiUrl = env.VITE_API_URL?.replace(/\/$/, '') || '';
export const configured = Boolean(apiUrl && userPoolId && clientId);

// Session tokens live in sessionStorage so they disappear when the tab closes.
const pool = configured ? new CognitoUserPool({UserPoolId: userPoolId, ClientId: clientId, Storage: sessionStorage}) : null;

export function login(username: string, password: string): Promise<void> {
  return new Promise((resolve, reject) => {
    if (!pool) return reject(new Error('Ứng dụng chưa có cấu hình AWS.'));
    const user = new CognitoUser({Username: username, Pool: pool, Storage: sessionStorage});
    user.authenticateUser(new AuthenticationDetails({Username: username, Password: password}), {
      onSuccess: () => resolve(),
      onFailure: () => reject(new Error('Không đăng nhập được. Kiểm tra tài khoản và mật khẩu.')),
      newPasswordRequired: () => reject(new Error('Tài khoản cần quản trị viên đặt mật khẩu trước khi sử dụng.')),
    });
  });
}

export function token(): Promise<string> {
  return new Promise((resolve, reject) => {
    const user = pool?.getCurrentUser();
    if (!user) return reject(new Error('Phiên đăng nhập đã kết thúc. Vui lòng đăng nhập lại.'));
    user.getSession((error: Error | null, session: CognitoUserSession | null) => {
      if (error || !session?.isValid()) return reject(new Error('Phiên đăng nhập đã hết hạn.'));
      resolve(session.getAccessToken().getJwtToken());
    });
  });
}

export const hasSession = () => Boolean(pool?.getCurrentUser());

export function logout() {
  pool?.getCurrentUser()?.signOut();
}

export async function api<T>(path: string, method = 'GET', body?: unknown, idempotencyKey?: string): Promise<T> {
  const jwt = await token();
  const headers: Record<string, string> = {
    Authorization: `Bearer ${jwt}`,
    'Content-Type': 'application/json',
  };
  if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey;

  let response: Response;
  try {
    response = await fetch(apiUrl + path, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch {
    throw new Error('Không kết nối được dịch vụ. Hãy kiểm tra mạng và thử lại.');
  }

  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.message || `Yêu cầu chưa thành công (${response.status}). Vui lòng thử lại.`);
  return data;
}
