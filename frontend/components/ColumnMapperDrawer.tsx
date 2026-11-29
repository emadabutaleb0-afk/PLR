"use client";
import { useEffect, useState, useMemo } from "react";
import { CheckCircle2, AlertTriangle, AlertCircle, ArrowRight, Wand2, Eye, Database, FileSpreadsheet } from "lucide-react";
import { Drawer } from "@/components/ui/overlay";
import { Badge, Button, Card, Select } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface MappingItem {
  target_field: string;
  target_type: "s" | "i" | "f" | "d" | "yn";
  required: boolean;
  matched_file_column: string | null;
  confidence: number;
  status: "auto_matched" | "suggested" | "unmapped" | "custom" | "exact";
  samples: string[];
}

interface InspectionResult {
  file_name: string;
  target_table: string;
  detected_table: string;
  table_confidence: number;
  total_columns: number;
  available_tables: string[];
  csv_columns: string[];
  unmapped_csv_columns: string[];
  mappings: MappingItem[];
  samples_per_col: Record<string, string[]>;
}

export function ColumnMapperDrawer({
  open,
  onClose,
  file,
  fileName,
  onSuccess,
}: {
  open: boolean;
  onClose: () => void;
  file?: File | null;
  fileName?: string;
  onSuccess?: () => void;
}) {
  const { t } = useI18n();
  const [loading, setLoading] = useState(false);
  const [applying, setApplying] = useState(false);
  const [inspection, setInspection] = useState<InspectionResult | null>(null);
  const [selectedTable, setSelectedTable] = useState<string>("");
  const [mappings, setMappings] = useState<Record<string, string>>({});
  const [saveTemplate, setSaveTemplate] = useState(true);
  const [showPreview, setShowPreview] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const fetchInspection = async (overrideTable?: string) => {
    if (!file && !fileName) return;
    setLoading(true);
    setErrorMsg("");
    try {
      let res: InspectionResult;
      const targetQuery = overrideTable ? `&target_table=${overrideTable}` : "";
      if (file) {
        const fd = new FormData();
        fd.append("file", file);
        res = await api(`/data/inspect?${targetQuery.slice(1)}`, {
          method: "POST",
          body: fd,
        });
      } else {
        res = await api(`/data/inspect?file_name=${encodeURIComponent(fileName || "")}${targetQuery}`, {
          method: "POST",
        });
      }

      setInspection(res);
      setSelectedTable(res.target_table);

      // Initialize mapping state
      const initialMap: Record<string, string> = {};
      res.mappings.forEach((m) => {
        if (m.matched_file_column) {
          initialMap[m.target_field] = m.matched_file_column;
        }
      });
      setMappings(initialMap);
    } catch (err: any) {
      setErrorMsg(err.message || t("Failed to inspect CSV schema."));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) {
      fetchInspection();
    } else {
      setInspection(null);
      setMappings({});
      setErrorMsg("");
    }
  }, [open, file, fileName]);

  const handleTableChange = (newTable: string) => {
    setSelectedTable(newTable);
    fetchInspection(newTable);
  };

  const handleFieldMappingChange = (targetField: string, csvCol: string) => {
    setMappings((prev) => {
      const next = { ...prev };
      if (!csvCol) {
        delete next[targetField];
      } else {
        next[targetField] = csvCol;
      }
      return next;
    });
  };

  const stats = useMemo(() => {
    if (!inspection) return { matched: 0, requiredMissing: 0, totalRequired: 0 };
    let matched = 0;
    let requiredMissing = 0;
    let totalRequired = 0;

    inspection.mappings.forEach((m) => {
      if (m.required) totalRequired++;
      if (mappings[m.target_field]) {
        matched++;
      } else if (m.required) {
        requiredMissing++;
      }
    });

    return { matched, requiredMissing, totalRequired };
  }, [inspection, mappings]);

  const handleApply = async () => {
    if (!inspection) return;
    setApplying(true);
    setErrorMsg("");
    try {
      if (saveTemplate) {
        await api("/data/mapping", {
          method: "POST",
          body: JSON.stringify({
            table: selectedTable,
            mappings,
          }),
        });
      }

      // If a file was staged, upload it mapped to the canonical target table
      if (file) {
        const fd = new FormData();
        const renamedFile = new File([file], selectedTable, { type: file.type || "text/csv" });
        fd.append("files", renamedFile);
        await api("/data/upload?auto_refresh=true", {
          method: "POST",
          body: fd,
        });
      } else {
        // Trigger import refresh
        await api("/data/import", { method: "POST" });
      }

      onSuccess?.();
      onClose();
    } catch (err: any) {
      setErrorMsg(err.message || t("Failed to apply mapping."));
    } finally {
      setApplying(false);
    }
  };

  const typeLabel = (t: string) => {
    switch (t) {
      case "i": return "Integer";
      case "f": return "Currency / Float";
      case "d": return "Date";
      case "yn": return "Yes / No";
      default: return "Text";
    }
  };

  return (
    <Drawer
      open={open}
      onClose={onClose}
      width="max-w-3xl"
      title={
        <div className="flex items-center gap-2">
          <Wand2 className="h-5 w-5 text-indigo-500" />
          <span>{t("Smart Column Mapping & Schema Resolver")}</span>
        </div>
      }
      subtitle={
        inspection ? (
          <span>
            {t("Inspecting")} <b className="text-slate-800 dark:text-slate-200">{inspection.file_name}</b> ({inspection.total_columns} {t("columns found")})
          </span>
        ) : t("Analyzing CSV structure and inferring target table...")
      }
      footer={
        <div className="flex items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={saveTemplate}
              onChange={(e) => setSaveTemplate(e.target.checked)}
              className="rounded border-line text-accent focus:ring-accent"
            />
            <span>{t("Remember this mapping template for future uploads")}</span>
          </label>
          <div className="flex items-center gap-2">
            <Button variant="ghost" onClick={onClose} disabled={applying}>
              {t("Cancel")}
            </Button>
            <Button
              variant="primary"
              loading={applying}
              disabled={loading || stats.requiredMissing > 0}
              onClick={handleApply}
            >
              {stats.requiredMissing > 0
                ? t("Map {n} required field(s)", { n: stats.requiredMissing })
                : t("Save & Refresh Data")}
            </Button>
          </div>
        </div>
      }
    >
      {loading ? (
        <div className="flex flex-col items-center justify-center py-16 gap-3">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-accent border-t-transparent" />
          <p className="text-sm text-slate-500">{t("Analyzing columns and matching schema aliases...")}</p>
        </div>
      ) : errorMsg ? (
        <div className="p-4 rounded-xl bg-rose-50 text-rose-700 text-sm border border-rose-200">
          {errorMsg}
        </div>
      ) : inspection ? (
        <div className="space-y-6">
          {/* Target Table Selector & Confidence Banner */}
          <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 p-4 rounded-2xl bg-sunken border border-line">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-xl bg-accent/10 text-accent">
                <Database className="h-5 w-5" />
              </div>
              <div>
                <div className="text-xs text-slate-500 font-medium">{t("Target System Table")}</div>
                <div className="flex items-center gap-2 mt-0.5">
                  <Select
                    value={selectedTable}
                    onChange={(e) => handleTableChange(e.target.value)}
                    className="font-semibold text-sm bg-surface"
                  >
                    {inspection.available_tables.map((tbl) => (
                      <option key={tbl} value={tbl}>
                        {tbl}
                      </option>
                    ))}
                  </Select>
                  {inspection.table_confidence >= 0.7 && (
                    <Badge kind="HEALTHY" className="text-[11px]">
                      {Math.round(inspection.table_confidence * 100)}% {t("match")}
                    </Badge>
                  )}
                </div>
              </div>
            </div>

            {/* Score pill */}
            <div className="flex items-center gap-2">
              <Badge kind={stats.requiredMissing === 0 ? "HEALTHY" : "CRITICAL"}>
                {stats.requiredMissing === 0 ? (
                  <span className="flex items-center gap-1">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {t("All required fields mapped")}
                  </span>
                ) : (
                  <span className="flex items-center gap-1">
                    <AlertCircle className="h-3.5 w-3.5" />
                    {t("{n} required field(s) unmapped", { n: stats.requiredMissing })}
                  </span>
                )}
              </Badge>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setShowPreview(!showPreview)}
                className="gap-1.5 text-xs"
              >
                <Eye className="h-3.5 w-3.5" />
                {showPreview ? t("Hide Preview") : t("Preview Mapped Data")}
              </Button>
            </div>
          </div>

          {/* Sample Data Preview Table */}
          {showPreview && (
            <Card className="p-4 overflow-x-auto space-y-2 bg-surface">
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-600 dark:text-slate-300">
                <FileSpreadsheet className="h-4 w-4 text-accent" />
                <span>{t("Live Ingestion Preview (Sample rows after mapping)")}</span>
              </div>
              <table className="w-full text-xs text-left rtl:text-right border-collapse">
                <thead>
                  <tr className="border-b border-line bg-sunken/50">
                    {inspection.mappings
                      .filter((m) => mappings[m.target_field])
                      .slice(0, 7)
                      .map((m) => (
                        <th key={m.target_field} className="p-2 font-medium text-slate-600 dark:text-slate-400">
                          {m.target_field}
                        </th>
                      ))}
                  </tr>
                </thead>
                <tbody>
                  {[0, 1, 2].map((rowIdx) => (
                    <tr key={rowIdx} className="border-b border-line/50 hover:bg-sunken/30">
                      {inspection.mappings
                        .filter((m) => mappings[m.target_field])
                        .slice(0, 7)
                        .map((m) => {
                          const csvCol = mappings[m.target_field];
                          const val = inspection.samples_per_col[csvCol]?.[rowIdx] ?? "—";
                          return (
                            <td key={m.target_field} className="p-2 font-mono text-slate-700 dark:text-slate-300">
                              {val}
                            </td>
                          );
                        })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}

          {/* Mapping Grid */}
          <div className="space-y-3">
            <div className="flex items-center justify-between text-xs text-slate-500 px-1">
              <span>{t("SYSTEM TARGET FIELD")}</span>
              <span>{t("YOUR FILE'S MATCHED COLUMN")}</span>
            </div>

            <div className="divide-y divide-line border border-line rounded-2xl overflow-hidden bg-surface">
              {inspection.mappings.map((m) => {
                const currentMapped = mappings[m.target_field] || "";
                const isAuto = m.confidence >= 0.85;
                const sampleValues = currentMapped ? inspection.samples_per_col[currentMapped] || [] : [];

                return (
                  <div
                    key={m.target_field}
                    className={cn(
                      "flex flex-col sm:flex-row items-start sm:items-center justify-between p-3.5 gap-3 transition hover:bg-sunken/40",
                      m.required && !currentMapped && "bg-rose-50/40 dark:bg-rose-950/20"
                    )}
                  >
                    {/* Left: System Target Field */}
                    <div className="min-w-0 max-w-sm">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-sm text-slate-900 dark:text-slate-100">
                          {m.target_field}
                        </span>
                        {m.required && (
                          <span className="text-xs font-bold text-rose-500" title={t("Required field")}>
                            *
                          </span>
                        )}
                        <span className="text-[11px] px-1.5 py-0.5 rounded bg-sunken text-slate-500 font-mono">
                          {typeLabel(m.target_type)}
                        </span>
                      </div>
                      {sampleValues.length > 0 && (
                        <div className="text-xs text-slate-500 mt-1 truncate">
                          <span className="text-slate-400">{t("e.g.")} </span>
                          <span className="font-mono text-slate-600 dark:text-slate-300">
                            {sampleValues.slice(0, 2).join(", ")}
                          </span>
                        </div>
                      )}
                    </div>

                    {/* Middle: Arrow indicator */}
                    <div className="hidden sm:block text-slate-300 dark:text-slate-600">
                      <ArrowRight className="h-4 w-4 rtl:rotate-180" />
                    </div>

                    {/* Right: CSV Column Selector */}
                    <div className="w-full sm:w-72 flex items-center gap-2">
                      <Select
                        value={currentMapped}
                        onChange={(e) => handleFieldMappingChange(m.target_field, e.target.value)}
                        className={cn(
                          "w-full text-xs font-mono",
                          m.required && !currentMapped
                            ? "border-rose-400 text-rose-600 focus:border-rose-500 focus:ring-rose-200"
                            : currentMapped
                            ? "border-line text-slate-800 dark:text-slate-200 font-medium"
                            : "text-slate-400"
                        )}
                      >
                        <option value="">{t("(None / Leave Empty)")}</option>
                        {inspection.csv_columns.map((c) => {
                          const sampleVal = inspection.samples_per_col[c]?.[0];
                          const label = sampleVal ? `${c} (${sampleVal.slice(0, 15)})` : c;
                          return (
                            <option key={c} value={c}>
                              {label}
                            </option>
                          );
                        })}
                      </Select>

                      {currentMapped && isAuto && (
                        <Badge kind="HEALTHY" className="shrink-0 text-[10px] py-0 px-1.5">
                          {t("Auto")}
                        </Badge>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      ) : null}
    </Drawer>
  );
}
