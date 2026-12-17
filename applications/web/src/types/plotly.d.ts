declare module "plotly.js-basic-dist-min" {
  export interface PlotlyTrace {
    type?: string;
    mode?: string;
    name?: string;
    x?: unknown[];
    y?: unknown[];
    text?: string[];
    marker?: Record<string, unknown>;
    [key: string]: unknown;
  }

  export interface PlotlyFigure {
    data: PlotlyTrace[];
    layout?: Record<string, unknown>;
    config?: Record<string, unknown>;
  }

  const Plotly: {
    newPlot: (
      root: HTMLElement,
      data: PlotlyTrace[],
      layout?: Record<string, unknown>,
      config?: Record<string, unknown>
    ) => Promise<HTMLElement>;
    react: (
      root: HTMLElement,
      data: PlotlyTrace[],
      layout?: Record<string, unknown>,
      config?: Record<string, unknown>
    ) => Promise<HTMLElement>;
    purge: (root: HTMLElement) => void;
  };
  export default Plotly;
}
