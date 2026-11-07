const PERIOD_LABELS = {
  daily: "يوميًا",
  monthly: "شهريًا",
  annual: "سنويًا",
} as const;

export type PricePeriod = keyof typeof PERIOD_LABELS | "";

interface Props {
  price: string | null | undefined;
  period?: PricePeriod;
}

export default function PropertyPrice({ price, period }: Props) {
  const text = (price ?? "").trim();

  // Sources store a listing with no price as "0".
  if (!text || /^[0,.]+$/.test(text)) {
    return <span className="text-sm font-medium text-slate-500">السعر عند التواصل</span>;
  }

  // The employee form takes free text, like "سعر السوق", so a unit may not apply.
  if (!/^[\d٠-٩,.\s]+$/.test(text)) {
    return <>{text}</>;
  }

  return (
    <>
      {text}
      <span className="text-sm font-medium text-slate-400">
        {" "}
        ريال{period ? ` / ${PERIOD_LABELS[period]}` : ""}
      </span>
    </>
  );
}
