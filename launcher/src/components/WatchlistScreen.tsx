import { ArrowLeft, Bookmark, Check, ChevronRight, Play, Plus, Trash2 } from "lucide-react";
import React, { useState } from "react";
import { translate } from "../services/translations";
import type { Language } from "../services/communityPreferences";
import { v11Bridge, WatchlistItem } from "../services/v11Bridge";

const PROVIDERS = [
  ["YouTube", "youtube"], ["Netflix", "netflix"], ["Prime Video", "primevideo"],
  ["ESPN", "espn"], ["Disney+", "disneyplus"], ["HBO Max", "hbomax"], ["Hulu", "hulu"], ["Peacock", "peacock"],
  ["JioHotstar", "jiohotstar"], ["SonyLIV", "sonyliv"], ["Kodi", "kodi"], ["Jellyfin", "jellyfin"]
] as const;
type Filter = "All" | "Up next" | "Watched";

interface Props {
  onFocus?: (id: string) => void;
  onBack?: () => void;
  items: WatchlistItem[];
  language: Language;
  onEditText: (label: string, initial: string, commit: (value: string) => void) => void;
  onOpen: (item: WatchlistItem) => void;
  onRefresh: () => void;
  onToast: (message: string) => void;
}

export function WatchlistScreen({ items, language, onEditText, onOpen, onRefresh, onToast, onBack, onFocus }: Props) {
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const [providerIndex, setProviderIndex] = useState(0);
  const [filter, setFilter] = useState<Filter>("Up next");
  const [busy, setBusy] = useState(false);
  const t = (label: string) => translate(language, label);
  const shown = items.filter(item => filter === "All" || (filter === "Watched" ? item.completed : !item.completed));
  const [provider, appId] = PROVIDERS[providerIndex];
  const run = async (action: () => Promise<{ ok: boolean; message?: string }>, success: () => void) => {
    if (busy) return;
    setBusy(true);
    try {
      const result = await action();
      if (!result.ok) { onToast(result.message || "Watchlist unavailable"); return; }
      success();
      onRefresh();
    } catch { onToast("Watchlist unavailable"); }
    finally { setBusy(false); }
  };
  const attrs = (id: string, row: number, col: number) => ({
    "data-focus-id": id, "data-focus-scope": "root", "data-focus-row": row, "data-focus-col": col
  });
  const filters: Filter[] = ["Up next", "Watched", "All"];
  const returnToFilter = () => onFocus?.("watchlist-filter-" + filters.indexOf(filter));
  return (
    <section data-testid="watchlist-screen" className="watchlist-screen overflow-y-auto min-h-0">
      <div className="watchlist-heading">
        <h1><Bookmark aria-hidden="true"/>{t("Watchlist")}</h1>
        {onBack && <button {...attrs("watchlist-back", 1, 0)} onClick={onBack}>
          <ArrowLeft aria-hidden="true"/>{t("Back to Search")}
        </button>}
      </div>
      <div className="watchlist-fields">
        <button {...attrs("watchlist-title", 2, 0)} onClick={() => onEditText(t("Title"), title, setTitle)}>
          <small>{t("Title")}</small><span>{title || t("Enter a title")}</span>
        </button>
        <button {...attrs("watchlist-provider", 2, 1)} onClick={() => setProviderIndex(i => (i + 1) % PROVIDERS.length)}>
          <small>{t("Provider")}</small><span>{provider} <ChevronRight aria-hidden="true"/></span>
        </button>
        <button {...attrs("watchlist-notes", 2, 2)} onClick={() => onEditText(t("Notes"), notes, setNotes)}>
          <small>{t("Notes")}</small><span>{notes || t("Optional")}</span>
        </button>
        <button {...attrs("watchlist-add", 2, 3)} disabled={!title.trim() || busy} onClick={() => {
          void run(() => v11Bridge.addWatchlist({title: title.trim(), notes: notes.trim(), provider, appId}), () => {
            setTitle(""); setNotes(""); setFilter("Up next"); onFocus?.("watchlist-filter-0"); onToast("Added to watchlist");
          });
        }}><Plus aria-hidden="true"/>{t("Add")}</button>
      </div>
      <div className="watchlist-filters">
        {filters.map((option, i) =>
          <button key={option} {...attrs("watchlist-filter-" + i, 3, i)} aria-pressed={filter === option}
            onClick={() => setFilter(option)}>{t(option)}
            <small aria-hidden="true">{option === "All" ? items.length : items.filter(item => !!item.completed === (option === "Watched")).length}</small>
          </button>)}
      </div>
      {!shown.length && <div className="watchlist-empty">
        <Bookmark aria-hidden="true"/><h2>{t(items.length ? "No titles in this view" : "No saved titles")}</h2>
        {!items.length && <p>{t("Add your first title above")}</p>}
      </div>}
      {shown.map((item, i) => (
        <article key={item.id} className="watchlist-item">
          <div><h2>{item.title}</h2><p>{item.provider}{item.notes ? " · " + item.notes : ""}</p></div>
          <button {...attrs("watchlist-open-" + item.id, i + 4, 0)} onClick={() => onOpen(item)}>
            <Play aria-hidden="true"/>{t("Open")}
          </button>
          <button {...attrs("watchlist-toggle-" + item.id, i + 4, 1)} disabled={busy}
            onClick={() => void run(() => v11Bridge.updateWatchlist(item.id, { completed: !item.completed }), returnToFilter)}>
            <Check aria-hidden="true"/>{t(item.completed ? "Mark unwatched" : "Mark watched")}
          </button>
          <button {...attrs("watchlist-remove-" + item.id, i + 4, 2)} disabled={busy}
            onClick={() => void run(() => v11Bridge.deleteWatchlist(item.id), () => {returnToFilter(); onToast("Removed from watchlist");})}>
            <Trash2 aria-hidden="true"/>{t("Remove")}
          </button>
        </article>
      ))}
    </section>
  );
}
