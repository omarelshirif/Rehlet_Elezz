/** The number as WhatsApp's link wants it: digits only, with the country code. */
function whatsappDigits(phone: string): string {
  const digits = phone.replace(/\D/g, "");
  // Sources write some advertiser numbers the local way, 05XXXXXXXX.
  return /^05\d{8}$/.test(digits) ? `966${digits.slice(1)}` : digits;
}

/** A number as staff use it: a press calls it, and the link beside it opens its WhatsApp chat. */
export default function EmployeePhoneLinks({ phone }: { phone: string }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-x-2">
      <a href={`tel:${phone}`} dir="ltr" className="hover:text-navy hover:underline" title="اتصال">
        {phone}
      </a>
      <a
        href={`https://wa.me/${whatsappDigits(phone)}`}
        target="_blank"
        rel="noopener noreferrer"
        className="text-xs font-medium text-emerald-700 underline"
      >
        واتساب
      </a>
    </span>
  );
}
