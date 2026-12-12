import { swatchCss } from "@/lib/skins";
import { useThemeMode } from "@/lib/themes";
import ThemePreview from "@/components/ThemePreview";

export const RARITY_COLORS = {
  common: "#a0a0a8",
  rare: "#00b8e6",
  epic: "#b967ff",
  legendary: "#ffb300",
  mythic: "#ff0066",
};

export const fmtSupply = (s) => (s == null ? "∞" : s);

export function RarityTag({ rarity }) {
  return (
    <span className="eb-rarity" style={{ color: RARITY_COLORS[rarity], borderColor: RARITY_COLORS[rarity] }}>
      {rarity}
    </span>
  );
}

export default function EditionCard({ edition, footer, testid }) {
  const mode = useThemeMode();
  return (
    <div className={`eb-ed-card r-${edition.rarity}`} style={{ borderColor: RARITY_COLORS[edition.rarity], "--rc": RARITY_COLORS[edition.rarity] }} data-testid={testid}>
      {edition.theme
        ? <div className="eb-ed-theme"><ThemePreview def={edition.theme} mode={mode} /></div>
        : <span className="eb-ed-swatch" style={swatchCss(edition)} />}
      <div className="eb-ed-body">
        <div className="eb-ed-name">{edition.name}</div>
        <div className="eb-ed-meta">
          <RarityTag rarity={edition.rarity} />
          <span className="eb-muted">#{edition.serial}/{fmtSupply(edition.supply)} · {edition.slot}</span>
        </div>
        {footer}
      </div>
    </div>
  );
}
