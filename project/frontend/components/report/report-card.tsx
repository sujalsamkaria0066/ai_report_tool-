import type { ReportSpec } from "../../lib/types";
import { InsightList } from "./insight-list";
import { RecommendationList } from "./recommendation-list";

type ReportCardProps = {
  report: ReportSpec;
};

function normalizeSections(report: ReportSpec) {
  if (!Array.isArray(report.sections)) return [];

  return report.sections
    .map((section, index) => {
      if (typeof section === "string") {
        const text = section.trim();
        if (!text) return null;
        return {
          id: `section-${index}`,
          heading: `Section ${index + 1}`,
          content: text,
        };
      }

      const heading =
        String(section.heading || section.title || `Section ${index + 1}`).trim();
      const content = String(section.content || section.body || "").trim();

      if (!heading && !content) return null;

      return {
        id: `section-${index}`,
        heading: heading || `Section ${index + 1}`,
        content,
      };
    })
    .filter(Boolean) as Array<{
      id: string;
      heading: string;
      content: string;
    }>;
}

const fontStack =
  '"Inter", "Segoe UI", "Roboto", "Helvetica Neue", Arial, sans-serif';

export function ReportCard({ report }: ReportCardProps) {
  const sections = normalizeSections(report);

  return (
    <article
      style={{
        border: "1px solid #dbe7f5",
        background:
          "linear-gradient(180deg, #ffffff 0%, #fbfdff 55%, #f8fbff 100%)",
        borderRadius: 24,
        padding: 24,
        display: "grid",
        gap: 22,
        boxShadow:
          "0 20px 45px rgba(15, 23, 42, 0.08), 0 6px 18px rgba(15, 23, 42, 0.05)",
        pageBreakInside: "avoid",
        fontFamily: fontStack,
        color: "#0f172a",
      }}
    >
      {/* HEADER */}
      <header
        style={{
          display: "grid",
          gap: 12,
          borderBottom: "1px solid #e5edf6",
          paddingBottom: 16,
        }}
      >
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 10,
            flexWrap: "wrap",
          }}
        >
          <span
            style={{
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              padding: "6px 12px",
              borderRadius: 999,
              background: "linear-gradient(135deg, #dbeafe 0%, #eff6ff 100%)",
              color: "#1d4ed8",
              fontSize: 11,
              fontWeight: 800,
              letterSpacing: "0.08em",
              textTransform: "uppercase",
              border: "1px solid #bfdbfe",
            }}
          >
            Business Report
          </span>
        </div>

        <h2
          style={{
            margin: 0,
            fontSize: 30,
            fontWeight: 800,
            color: "#0f172a",
            lineHeight: 1.2,
            letterSpacing: "-0.02em",
          }}
        >
          {report.title || "Business Report"}
        </h2>

        <p
          style={{
            margin: 0,
            fontSize: 15,
            lineHeight: 1.8,
            color: "#475569",
            maxWidth: 900,
          }}
        >
          A structured, document-grounded report designed for quick reading and
          clear decision support.
        </p>
      </header>

      {/* SUMMARY */}
      {report.summary && (
        <section
          style={{
            background:
              "linear-gradient(180deg, #eff6ff 0%, #f8fbff 100%)",
            padding: 18,
            borderRadius: 18,
            border: "1px solid #cfe1ff",
            pageBreakInside: "avoid",
            display: "grid",
            gap: 10,
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}
          >
            <div
              style={{
                width: 8,
                height: 8,
                borderRadius: 999,
                background: "#2563eb",
              }}
            />
            <h3
              style={{
                margin: 0,
                fontSize: 15,
                fontWeight: 800,
                color: "#1e3a8a",
                letterSpacing: "-0.01em",
              }}
            >
              Executive Summary
            </h3>
          </div>

          <p
            style={{
              margin: 0,
              fontSize: 15,
              lineHeight: 1.9,
              color: "#1e293b",
              fontWeight: 400,
            }}
          >
            {report.summary}
          </p>
        </section>
      )}

      {/* INSIGHTS + RECOMMENDATIONS */}
      <section
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
          gap: 16,
        }}
      >
        {report.insights?.length > 0 && (
          <div
            style={{
              border: "1px solid #e2e8f0",
              borderRadius: 18,
              padding: 18,
              background: "#ffffff",
              boxShadow: "0 6px 18px rgba(15, 23, 42, 0.04)",
              pageBreakInside: "avoid",
              display: "grid",
              gap: 12,
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
              }}
            >
              <div
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: 12,
                  background: "#eff6ff",
                  color: "#1d4ed8",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 16,
                  fontWeight: 800,
                }}
              >
                I
              </div>
              <h4
                style={{
                  margin: 0,
                  fontSize: 18,
                  fontWeight: 800,
                  color: "#0f172a",
                  letterSpacing: "-0.01em",
                }}
              >
                Key Insights
              </h4>
            </div>

            <div
              style={{
                fontSize: 14.5,
                lineHeight: 1.85,
                color: "#334155",
              }}
            >
              <InsightList insights={report.insights} />
            </div>
          </div>
        )}

        {report.recommendations?.length > 0 && (
          <div
            style={{
              border: "1px solid #e2e8f0",
              borderRadius: 18,
              padding: 18,
              background: "#ffffff",
              boxShadow: "0 6px 18px rgba(15, 23, 42, 0.04)",
              pageBreakInside: "avoid",
              display: "grid",
              gap: 12,
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
              }}
            >
              <div
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: 12,
                  background: "#ecfeff",
                  color: "#0f766e",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 16,
                  fontWeight: 800,
                }}
              >
                R
              </div>
              <h4
                style={{
                  margin: 0,
                  fontSize: 18,
                  fontWeight: 800,
                  color: "#0f172a",
                  letterSpacing: "-0.01em",
                }}
              >
                Recommendations
              </h4>
            </div>

            <div
              style={{
                fontSize: 14.5,
                lineHeight: 1.85,
                color: "#334155",
              }}
            >
              <RecommendationList recommendations={report.recommendations} />
            </div>
          </div>
        )}
      </section>

      {/* SECTIONS */}
      {sections.length > 0 && (
        <section style={{ display: "grid", gap: 14 }}>
          <h4
            style={{
              margin: 0,
              fontSize: 20,
              fontWeight: 800,
              color: "#0f172a",
              letterSpacing: "-0.01em",
            }}
          >
            Detailed Sections
          </h4>

          <div style={{ display: "grid", gap: 14 }}>
            {sections.map((section) => (
              <div
                key={section.id}
                style={{
                  border: "1px solid #e5edf6",
                  borderRadius: 18,
                  padding: 18,
                  background: "linear-gradient(180deg, #ffffff 0%, #fcfdff 100%)",
                  pageBreakInside: "avoid",
                  display: "grid",
                  gap: 10,
                }}
              >
                <h5
                  style={{
                    margin: 0,
                    fontSize: 17,
                    fontWeight: 800,
                    color: "#0f172a",
                    lineHeight: 1.4,
                  }}
                >
                  {section.heading}
                </h5>

                <p
                  style={{
                    margin: 0,
                    fontSize: 15,
                    lineHeight: 1.9,
                    color: "#334155",
                  }}
                >
                  {section.content}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* CONCLUSION */}
      {report.conclusion && (
        <section
          style={{
            borderTop: "1px solid #e5edf6",
            paddingTop: 16,
            pageBreakInside: "avoid",
            display: "grid",
            gap: 10,
          }}
        >
          <h4
            style={{
              margin: 0,
              fontSize: 20,
              fontWeight: 800,
              color: "#0f172a",
              letterSpacing: "-0.01em",
            }}
          >
            Conclusion
          </h4>

          <p
            style={{
              margin: 0,
              fontSize: 15,
              lineHeight: 1.9,
              color: "#334155",
            }}
          >
            {report.conclusion}
          </p>
        </section>
      )}
    </article>
  );
}