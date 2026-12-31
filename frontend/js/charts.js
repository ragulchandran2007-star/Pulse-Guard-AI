/* Chart.js reusable helpers with theme awareness */
const ChartHelpers = {
  instances: {},

  colors() {
    const isLight = document.documentElement.getAttribute("data-theme") === "light";
    return {
      grid: isLight ? "rgba(15, 23, 42, 0.08)" : "rgba(148, 163, 184, 0.12)",
      text: isLight ? "#475569" : "#94a3b8",
      blue: "#3b82f6",
      amber: "#f59e0b",
      red: "#ef4444",
      green: "#10b981",
      cyan: "#06b6d4",
    };
  },

  destroy(id) {
    if (this.instances[id]) {
      this.instances[id].destroy();
      delete this.instances[id];
    }
  },

  destroyAll() {
    Object.keys(this.instances).forEach((id) => this.destroy(id));
  },

  createLineChart(canvasId, label, color, labels = [], data = [], unit = "") {
    this.destroy(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return null;
    const c = this.colors();
    const chart = new Chart(canvas, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label,
            data,
            borderColor: color,
            backgroundColor: `${color}22`,
            fill: true,
            tension: 0.35,
            borderWidth: 2,
            pointRadius: 2,
            pointHoverRadius: 5,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: { duration: 250 },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.parsed.y} ${unit}`,
            },
          },
        },
        scales: {
          x: { grid: { color: c.grid }, ticks: { color: c.text, maxTicksLimit: 7 } },
          y: { grid: { color: c.grid }, ticks: { color: c.text } },
        },
      },
    });
    this.instances[canvasId] = chart;
    return chart;
  },

  pushPoint(canvasId, label, value, maxPoints = 25) {
    const chart = this.instances[canvasId];
    if (!chart) return;
    chart.data.labels.push(label);
    chart.data.datasets[0].data.push(value);
    if (chart.data.labels.length > maxPoints) {
      chart.data.labels.shift();
      chart.data.datasets[0].data.shift();
    }
    chart.update("none");
  },

  createBarChart(canvasId, labels, data, label, color) {
    this.destroy(canvasId);
    const canvas = document.getElementById(canvasId);
    if (!canvas || typeof Chart === "undefined") return null;
    const c = this.colors();
    const chart = new Chart(canvas, {
      type: "bar",
      data: {
        labels,
        datasets: [{ label, data, backgroundColor: color, borderRadius: 6 }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { grid: { display: false }, ticks: { color: c.text } },
          y: { beginAtZero: true, grid: { color: c.grid }, ticks: { color: c.text } },
        },
      },
    });
    this.instances[canvasId] = chart;
    return chart;
  },
};
