import {
  Action,
  ActionPanel,
  Icon,
  List,
  showToast,
  Toast,
} from "@raycast/api";
import { useCachedPromise } from "@raycast/utils";
import { getRecentScreenshots, reprocessScreenshot } from "./lib/api";
import { CATEGORY_ICONS, formatTimeAgo } from "./lib/types";

export default function Reprocess() {
  const { data, isLoading, revalidate } = useCachedPromise(
    () => getRecentScreenshots(50),
    [],
    { keepPreviousData: true }
  );

  return (
    <List isLoading={isLoading} searchBarPlaceholder="Select a screenshot to reprocess...">
      {data?.map((s) => (
        <List.Item
          key={s.id}
          icon={CATEGORY_ICONS[s.category] || "📁"}
          title={s.renamed_name}
          subtitle={s.summary || ""}
          accessories={[
            { tag: s.category },
            { text: formatTimeAgo(s.created_at) },
          ]}
          actions={
            <ActionPanel>
              <Action
                title="Reprocess with AI"
                icon={Icon.ArrowClockwise}
                onAction={async () => {
                  try {
                    await showToast(Toast.Style.Animated, "Reprocessing...", s.renamed_name);
                    const result = await reprocessScreenshot(s.id);
                    await showToast(
                      Toast.Style.Success,
                      "Reprocessed!",
                      `Category: ${result.category} | ${result.summary?.slice(0, 60) || ""}`
                    );
                    revalidate();
                  } catch (e) {
                    await showToast(Toast.Style.Failure, "Failed", String(e));
                  }
                }}
              />
              <Action.Open title="Open Screenshot" target={s.current_path} />
              <Action.ShowInFinder path={s.current_path} />
            </ActionPanel>
          }
        />
      ))}
    </List>
  );
}
