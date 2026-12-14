/**
 * Appwrite auth errors often surface as HTTP 403 when the browser origin is not
 * registered as a Web platform — this is not a FastAPI/CORS issue on our backend.
 */
export function formatAppwriteAuthError(err: unknown, context: string): string {
  const e = err as { message?: string; code?: number };
  const msg = e?.message ?? String(err);
  const code = e?.code;
  const looks403 =
    code === 403 || /\b403\b/i.test(msg) || /forbidden/i.test(msg);

  if (looks403) {
    return (
      `${context}: ${msg} ` +
      'Register this app’s origin in Appwrite Console → your project → Overview → ' +
      'Platforms → Web (e.g. hostname `localhost` for http://localhost:3000). ' +
      'Confirm `NEXT_PUBLIC_APPWRITE_ENDPOINT` matches your region (…cloud.appwrite.io/v1) ' +
      'and `NEXT_PUBLIC_APPWRITE_PROJECT_ID` is your project ID.'
    );
  }

  return msg ? `${context}: ${msg}` : context;
}
