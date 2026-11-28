import BrandLogo from "@/components/BrandLogo";
import NajdiBand from "@/components/NajdiBand";
import { BRAND_NAME, BRAND_PHONE } from "@/lib/brand";

export default function Footer() {
  return (
    <footer className="text-white mt-20">
      <NajdiBand color="#0f172a" />
      <div className="bg-navy">
      <div className="container mx-auto px-4 py-12 flex flex-col md:flex-row justify-between gap-8">
        <div>
          <BrandLogo onDark />
          <p className="text-slate-400 text-sm mt-4 max-w-sm leading-relaxed">
            عقارات للبيع والإيجار في مدينة الرياض.
          </p>
        </div>
        <div>
          <p className="text-sm text-slate-400 mb-2">تواصل معنا</p>
          <a href={`tel:${BRAND_PHONE}`} dir="ltr" className="text-lg font-medium hover:text-gold transition">
            {BRAND_PHONE}
          </a>
        </div>
      </div>
      <div className="border-t border-white/10">
        <p className="container mx-auto px-4 py-4 text-xs text-slate-500">
          © {new Date().getFullYear()} جميع الحقوق محفوظة لـ{BRAND_NAME}
        </p>
      </div>
      </div>
    </footer>
  );
}
