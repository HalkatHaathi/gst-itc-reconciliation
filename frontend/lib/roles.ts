// Who does what. Mirrors backend/app/auth.py, which is what actually enforces it: an owner can do the team's work, never the CA's.
export const can = (role: string, ...roles: string[]) =>
  roles.includes(role) || (role === "owner" && roles.some((r) => r === "executive" || r === "approver"));
export const ROLE: Record<string, string> = { owner: "Owner", executive: "Accounts executive", approver: "Approver", ca: "CA", auditor: "Auditor" };
