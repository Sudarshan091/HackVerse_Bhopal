export const routeLabels = {
  reuse: "Reuse",
  repair: "Repair",
  donate: "Donate",
  sell: "Sell",
  recycle: "Recycle",
  compost: "Compost or wet collection",
  specialized_collection: "Specialized collection",
  residual_disposal: "Separate disposal",
  needs_confirmation: "Needs confirmation",
};

export const categoryLabels = {
  wet: "Wet waste",
  dry: "Dry waste",
  sanitary: "Sanitary waste",
  special_care: "Special-care waste",
  e_waste: "Electronic waste",
  battery_waste: "Battery waste",
  other: "Other material",
  unknown: "Unidentified item",
};

export const node = (id) => document.getElementById(id);

export function setText(id, value) {
  node(id).textContent = value ?? "";
}

export function showText(id, value) {
  setText(id, value);
  node(id).hidden = !value;
}

export function jsonPost(body) {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

export async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, { ...options, signal: AbortSignal.timeout(45_000) });
  } catch (error) {
    const message = error.name === "TimeoutError"
      ? "This request took too long. Please try again."
      : "Could not connect to Unbin. Check your connection and try again.";
    throw new Error(message);
  }
  const result = await response.json().catch(() => null);
  if (!response.ok || !result?.ok) {
    throw new Error(result?.error?.message || "Something went wrong. Please try again.");
  }
  return result;
}
