import { useText } from "@/app/providers";
import type { Assessment } from "@/lib/api";

export function EvidenceSummary({ report, compact = false }: {
  report: Assessment;
  compact?: boolean;
}) {
  const t = useText();
  const checks = report.evidence_checks;
  const missing = t("Unavailable", "उपलब्ध नहीं");
  const integrity = checks?.integrity === "duplicate"
    ? t("Duplicate detected", "मिलती-जुलती फ़ोटो मिली")
    : checks?.integrity === "no_duplicate_detected"
      ? t("No duplicate detected", "मिलती-जुलती फ़ोटो नहीं मिली")
      : missing;
  const rows = [
    [t("Photo quality", "फ़ोटो की गुणवत्ता"), checks?.photo_quality == null ? missing : checks.photo_quality + "/100"],
    [t("Integrity", "फ़ोटो का दोहराव"), integrity],
    [t("Weather match", "मौसम का मिलान"), checks?.weather == null ? missing : checks.weather + "/100"],
    [t("RGB VARI (proxy)", "आरजीबी VARI (अनुमान)"), checks?.vegetation?.toFixed(4) ?? missing],
  ];

  return (
    <div className="space-y-2 text-xs text-zinc-300">
      {report.historical && <p className="font-semibold text-zinc-400">{t("Historical", "पुराना रिकॉर्ड")}</p>}
      {report.manual_check_needed && (
        <p className="font-semibold text-amber-300">{t("Manual check needed", "अधिकारी की जाँच आवश्यक है")}</p>
      )}
      <p>{t("Checks completed", "पूरी हुई जाँचें")} {checks ? checks.completed + "/" + checks.total : missing}</p>
      {!compact && <dl className="space-y-2">{rows.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-3">
          <dt>{label}</dt>
          <dd className="text-right">{value}</dd>
        </div>
      ))}</dl>}
    </div>
  );
}
