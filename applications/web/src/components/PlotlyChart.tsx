import React, { useEffect, useRef, useState } from "react";
import Plotly, { PlotlyFigure } from "plotly.js-basic-dist-min";

interface PlotlyChartProps {
  figure: PlotlyFigure;
  darkMode?: boolean;
  height?: number;
}

export const PlotlyChart: React.FC<PlotlyChartProps> = ({ figure, darkMode = false, height = 340 }) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [renderError, setRenderError] = useState<string | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    setRenderError(null);

    const layout: Record<string, unknown> = {
      autosize: true,
      height,
      margin: { l: 55, r: 24, t: 44, b: 48 },
      paper_bgcolor: darkMode ? "#121b25" : "#ffffff",
      plot_bgcolor: darkMode ? "#0b1118" : "#f5f7fa",
      font: { color: darkMode ? "#edf2f7" : "#131d27", size: 11 },
      ...(figure.layout || {}),
    };

    Plotly.react(el, figure.data || [], layout, {
      responsive: true,
      displaylogo: false,
      ...(figure.config || {}),
    }).catch((err: unknown) => {
      setRenderError(err instanceof Error ? err.message : "Failed to render Plotly chart.");
    });

    return () => {
      Plotly.purge(el);
    };
  }, [figure, darkMode, height]);

  if (renderError) {
    return <div className="p-3 rounded-lg text-xs sci-alert-error">{renderError}</div>;
  }

  return <div ref={containerRef} className="w-full overflow-hidden rounded-lg" style={{ minHeight: height }} />;
};
