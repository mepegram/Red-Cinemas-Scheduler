export function displayPositionName(name: string): string {
  return name.trim().toLowerCase() === "ushers" ? "Usher" : name;
}

export function formatStatusLabel(status: string): string {
  const label = status.replace(/_/g, " ");
  return label.charAt(0).toUpperCase() + label.slice(1);
}
