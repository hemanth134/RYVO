import { SecureStoragePlugin } from "capacitor-secure-storage-plugin";

const TOKEN_KEY = "passenger_token";
const MISSING_KEY_MESSAGE = "Item with given key does not exist";

function isNativeApp() {
  return window.RYVO_NATIVE_APP === true;
}

export async function getPassengerToken() {
  if (isNativeApp()) {
    try {
      const { value } = await SecureStoragePlugin.get({ key: TOKEN_KEY });
      return value || null;
    } catch (error) {
      if (error.message?.includes(MISSING_KEY_MESSAGE)) return null;
      throw error;
    }
  }

  return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY);
}

export async function setPassengerToken(token) {
  if (isNativeApp()) {
    await SecureStoragePlugin.set({ key: TOKEN_KEY, value: token });
    localStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(TOKEN_KEY);
    return;
  }

  localStorage.setItem(TOKEN_KEY, token);
}

export async function clearPassengerToken() {
  if (isNativeApp()) {
    try {
      await SecureStoragePlugin.remove({ key: TOKEN_KEY });
    } catch (error) {
      if (!error.message?.includes(MISSING_KEY_MESSAGE)) throw error;
    }
  }

  localStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(TOKEN_KEY);
}
