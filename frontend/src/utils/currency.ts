const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

export function formatINR(amount: number | undefined | null): string {
  const val = Number(amount ?? 0);
  if (!Number.isFinite(val)) return "₹0";
  return inrFormatter.format(Math.round(val));
}
