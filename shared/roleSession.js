const ACTIVE_ROLE_KEY = "lhb_active_role";
const ROLE_SESSION_KEYS = {
  ADMIN: ["lhb_admin_token", "lhb_admin"],
  CUSTOMER: ["passenger_token", "passenger_data"],
  DRIVER: ["driver_token", "driver_details"]
};
const ROLE_SESSION_EVENT = "lhb-role-session-changed";

export function getActiveRole() {
  return localStorage.getItem(ACTIVE_ROLE_KEY);
}

export function isActiveRole(role) {
  return getActiveRole() === role;
}

export function activateRole(role) {
  if (!ROLE_SESSION_KEYS[role]) {
    throw new Error(`Unknown LHB account role: ${role}`);
  }

  Object.entries(ROLE_SESSION_KEYS).forEach(([otherRole, keys]) => {
    if (otherRole === role) return;
    keys.forEach((key) => {
      localStorage.removeItem(key);
      sessionStorage.removeItem(key);
    });
  });
  localStorage.setItem(ACTIVE_ROLE_KEY, role);
  window.dispatchEvent(new CustomEvent(ROLE_SESSION_EVENT, { detail: role }));
}

export function clearRole(role) {
  const keys = ROLE_SESSION_KEYS[role];
  if (!keys) return;

  keys.forEach((key) => {
    localStorage.removeItem(key);
    sessionStorage.removeItem(key);
  });
  if (getActiveRole() === role) {
    localStorage.removeItem(ACTIVE_ROLE_KEY);
  }
  window.dispatchEvent(new CustomEvent(ROLE_SESSION_EVENT, {
    detail: getActiveRole()
  }));
}

export function subscribeToRoleChanges(listener) {
  const handleCustomEvent = (event) => listener(event.detail);
  const handleStorageEvent = (event) => {
    if (event.key === ACTIVE_ROLE_KEY) listener(event.newValue);
  };

  window.addEventListener(ROLE_SESSION_EVENT, handleCustomEvent);
  window.addEventListener("storage", handleStorageEvent);
  return () => {
    window.removeEventListener(ROLE_SESSION_EVENT, handleCustomEvent);
    window.removeEventListener("storage", handleStorageEvent);
  };
}
