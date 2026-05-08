import {
  Action,
  ActionPanel,
  Icon,
  List,
  showToast,
  Toast,
  Clipboard,
  open,
} from "@raycast/api";
import { useCachedPromise } from "@raycast/utils";
import { getRecentScreenshots, reprocessScreenshot } from "./lib/api";
import { CATEGORY_ICONS, formatTimeAgo, formatFileSize, type Screenshot } from "./lib/types";

export default function RecentScreenshots() {
  const { data, isLoading, revalidate } = useCachedPromise(
    () => getRecentScreenshots(30),
    [],
    { keepPreviousData: true }
  );

  return (
    <List isLoading={isLoading} searchBarPlaceholder="Filter recent screenshots...">
      {data?.map((s) => (
        <List.Item
          key={s.id}
          icon={CATEGORY_ICONS[s.category] || "📁"}
          title={s.renamed_name}
          subtitle={s.summary || ""}
          accessories={[
            { tag: s.category },
            { text: formatTimeAgo(s.created_at) },
            { text: formatFileSize(s.file_size) },
          ]}
          actions={
            <ActionPanel>
              <ActionPanel.Section title="Open">
                <Action.Open title="Open Screenshot" target={s.current_path} />
                <Action.ShowInFinder path={s.current_path} />
              </ActionPanel.Section>
              <ActionPanel.Section title="Copy">
                <Action
                  title="Copy OCR Text"
                  icon={Icon.Clipboard}
                  shortcut={{ modifiers: ["cmd"], key: "c" }}
                  onAction={async () => {
                    if (s.ocr_text) {
                      await Clipboard.copy(s.ocr_text);
                      await showToast(Toast.Style.Success, "OCR text copied");
                    } else {
                      await showToast(Toast.Style.Failure, "No OCR text available");
                    }
                  }}
                />
                <Action
                  title="Copy Summary"
                  icon={Icon.Text}
                  shortcut={{ modifiers: ["cmd", "shift"], key: "c" }}
                  onAction={async () => {
                    if (s.summary) {
                      await Clipboard.copy(s.summary);
                      await showToast(Toast.Style.Success, "Summary copied");
                    }
                  }}
                />
                <Action.CopyToClipboard title="Copy File Path" content={s.current_path} />
              </ActionPanel.Section>
              <ActionPanel.Section title="Actions">
                <Action
                  title="Reprocess with AI"
                  icon={Icon.ArrowClockwise}
                  shortcut={{ modifiers: ["cmd"], key: "r" }}
                  onAction={async () => {
                    try {
                      await showToast(Toast.Style.Animated, "Reprocessing...");
                      await reprocessScreenshot(s.id);
                      await showToast(Toast.Style.Success, "Reprocessed successfully");
                      revalidate();
                    } catch (e) {
                      await showToast(Toast.Style.Failure, "Reprocess failed", String(e));
                    }
                  }}
                />
              </ActionPanel.Section>
            </ActionPanel>
          }
        />
      ))}
    </List>
  );
}
