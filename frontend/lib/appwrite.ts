import { Client, Account, Databases, Storage } from 'appwrite';

const client = new Client();

/** Docs sometimes use NEXT_PUBLIC_APPWRITE_PROJECT; we support both. */
const endpoint = process.env.NEXT_PUBLIC_APPWRITE_ENDPOINT;
const project =
  process.env.NEXT_PUBLIC_APPWRITE_PROJECT_ID ||
  process.env.NEXT_PUBLIC_APPWRITE_PROJECT;

if (!endpoint) {
  console.error(
    'NEXT_PUBLIC_APPWRITE_ENDPOINT is not defined (e.g. https://<region>.cloud.appwrite.io/v1)'
  );
}

if (!project) {
  console.error(
    'Set NEXT_PUBLIC_APPWRITE_PROJECT_ID (or NEXT_PUBLIC_APPWRITE_PROJECT) to your Appwrite project ID'
  );
}

client
  .setEndpoint(endpoint || 'http://localhost/v1')
  .setProject(project || '');

export const account = new Account(client);
export const databases = new Databases(client);
export const storage = new Storage(client);
export { client };
