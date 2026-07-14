const BASE = '';

export async function fetchStatus() {
  const r = await fetch(`${BASE}/api/status`);
  return r.json();
}

export async function fetchFetchedTweets() {
  const r = await fetch(`${BASE}/api/fetched-tweets`);
  return r.ok ? r.json() : null;
}

export async function postFetchTweets(handles) {
  const r = await fetch(`${BASE}/api/fetch-tweets`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ handles }),
  });
  return r.json();
}

export async function fetchBusinessTweets() {
  const r = await fetch(`${BASE}/api/business-tweets`);
  return r.ok ? r.json() : null;
}

export async function postBusinessTweets(businessBrief) {
  const r = await fetch(`${BASE}/api/generate/business-tweets`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ business_brief: businessBrief }),
  });
  return r.json();
}

export async function fetchFetchedVideos() {
  const r = await fetch(`${BASE}/api/fetched-videos`);
  return r.ok ? r.json() : null;
}

export async function postFetchVideos(channels) {
  const r = await fetch(`${BASE}/api/fetch-videos`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ channels }),
  });
  return r.json();
}

export async function fetchBusinessVideos() {
  const r = await fetch(`${BASE}/api/business-videos`);
  return r.ok ? r.json() : null;
}

export async function postBusinessVideos(businessBrief) {
  const r = await fetch(`${BASE}/api/generate/business-videos`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ business_brief: businessBrief }),
  });
  return r.json();
}
