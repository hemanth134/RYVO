export const API_URL = window.LHB_API_URL
  || import.meta.env.VITE_API_URL
  || "/api";

export async function parseApiResponse(response) {
  const body = await response.text();
  if (!body.trim()) {
    if (response.status >= 500) {
      throw new Error(
        `The LHB backend is unavailable (HTTP ${response.status}). Start the Flask server on 127.0.0.1:5000 and try again.`
      );
    }
    throw new Error(
      `The server returned an empty response (HTTP ${response.status}).`
    );
  }

  try {
    return JSON.parse(body);
  } catch {
    throw new Error(
      `The server returned an invalid response (HTTP ${response.status}). Check that the frontend is connected to the LHB API.`
    );
  }
}
