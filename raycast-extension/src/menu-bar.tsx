import { Icon, MenuBarExtra, open, showHUD } from "@raycast/api";
import { useCachedPromise } from "@raycast/utils";
import { getRecentScreenshots, getHealth } from "./lib/api";
import { CATEGORY_ICONS, formatTimeAgo } from "./lib/types";

export default function MenuBar() {
  const { data: screenshots, isLoading } = useCachedPromise(
    () => getRecentScreenshots(5),
    [],
    { keepPreviousData: true }
  );

  const { data: health } = useCachedPromise(() => getHealth(), [], {
    keepPreviousData: true,
  });

  const count = health?.db_count ?? 0;

  return (
    <MenuBarExtra
      icon={Icon.Camera}
      tooltip={`Smart Screenshots — ${count} indexed`}
      isLoading={isLoading}
    >
      <MenuBarExtra.Section title="Latest Screenshots">
        {screenshots?.map((s) => (
          <MenuBarExtra.Item
            key={s.id}
            icon={CATEGORY_ICONS[s.category] || "📁"}
            title={s.renamed_name.length > 35 ? s.renamed_name.slice(0, 35) + "…" : s.renamed_name}
            subtitle={formatTimeAgo(s.created_at)}
            onAction={() => open(s.current_path)}
          />
        ))}
        {(!screenshots || screenshots.length === 0) && (
          <MenuBarExtra.Item title="No screenshots yet" />
        )}
      </MenuBarExtra.Section>

      <MenuBarExtra.Section title="Quick Actions">
        <MenuBarExtra.Item
          icon={Icon.Folder}
          title="Open Screenshots Folder"
          onAction={() => open("~/Documents/screenshots")}
        />
        <MenuBarExtra.Item
          icon={Icon.BarChart}
          title={`${count} screenshots indexed`}
        />
        <MenuBarExtra.Item
          icon={health?.ollama_ok ? Icon.CheckCircle : Icon.XMarkCircle}
          title={health?.ollama_ok ? `Ollama: ${health.model}` : "Ollama: offline"}
        />
      </MenuBarExtra.Section>
    </MenuBarExtra>
  );
}
