export type Org = { id: number; name: string; role: string };
export type Profile = {
  id: number;
  name: string;
  email: string;
  organizations: Org[];
};
export type User = {
  org_id: number;
  user_id: number;
  org: string;
  role: string;
};
type Item = { id: number; title: string; name: string; created_at: string };
export type Workspace = {
  policy: { id: number; threshold: number } | null;
  email_enabled: boolean;
  notifications: {
    id: number;
    body: string;
    seen: boolean;
    created_at: string;
  }[];
  members: { user_id: number; name: string; active: boolean; role: string }[];
  projects: (Item & {
    creator_id: number;
    budget: number;
    steps: number;
    stage: number;
    decisions?: { name: string; at: string }[] | null;
    first_reviewer: number | null;
    rationale: string;
    status: string;
  })[];
  events: (Item & { action: string })[];
};
export async function api<T>(
  path: string,
  user?: User,
  body?: object,
  method?: string,
): Promise<T> {
  const response = await fetch(
    "/api/" + (user ? "organizations/" + user.org_id + "/" : "") + path,
    {
      headers: { "X-TenantForge": "1", "Content-Type": "application/json" },
      method: method ?? (body ? "POST" : "GET"),
      body: JSON.stringify(body),
    },
  );
  if (response.status === 401 && user && path === "workspace")
    window.location.reload();
  const data = await response.json();
  if (!response.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : (data.detail?.[0]?.msg ?? "Check your input."),
    );
  return data;
}
