(function () {
    const dataElement = document.getElementById("dashboard-data");
    if (!dataElement) {
        return;
    }

    const dashboardData = JSON.parse(dataElement.textContent);
    const chartRoots = {
        overview: document.getElementById("overview-interactive"),
        cards: document.getElementById("cards-interactive"),
        routes: document.getElementById("routes-interactive"),
        terminals: document.getElementById("terminals-interactive"),
        rules: document.getElementById("rules-interactive"),
    };

    const palette = ["#21a038", "#00b5e2", "#1473e6", "#ffdd2d", "#ff6b1a", "#6a56f6"];
    const valueLabels = {
        cardsHit: "Карт под правилом",
        suspiciousTx: "Подозрительные операции",
        riskScore: "Риск-скор",
        maxDay: "Максимум поездок за день",
        fiveMin: "Пик за 5 минут",
        hour: "Пик за час",
        rules: "Сработало правил",
        share: "Доля риска",
        peak: "Пиковый поток",
        value: "Порог",
    };

    const tooltip = document.createElement("div");
    tooltip.className = "chart-tooltip";
    document.body.appendChild(tooltip);

    function formatNumber(value, unit) {
        const number = Number(value || 0);
        const formatted = number >= 1000
            ? Math.round(number).toLocaleString("ru-RU")
            : Number.isInteger(number)
                ? String(number)
                : number.toFixed(1).replace(".", ",");
        return unit === "%" ? `${formatted}%` : `${formatted} ${unit || ""}`.trim();
    }

    function detailFor(item, datasetKey, valueKey, unit) {
        const value = formatNumber(item[valueKey], unit);
        const base = `<strong>${item.fullLabel || item.label}</strong><span>${valueLabels[valueKey] || valueKey}: ${value}</span>`;
        if (datasetKey === "cards") {
            return `${base}<small>Регион ${item.region}; правил: ${item.rules}; 5 минут: ${item.fiveMin}; час: ${item.hour}</small>`;
        }
        if (datasetKey === "routes") {
            return `${base}<small>${item.carrier || "перевозчик не указан"}</small><small>${item.reasons || ""}</small>`;
        }
        if (datasetKey === "terminals") {
            return `${base}<small>${item.reasons || ""}</small>`;
        }
        if (datasetKey === "rules") {
            return `${base}<small>${item.threshold || ""}</small>`;
        }
        if (datasetKey === "thresholds") {
            return `${base}<small>${item.humanThreshold || ""}</small><small>${item.humanBaseline || ""}</small>`;
        }
        return base;
    }

    function showTooltip(event, html) {
        tooltip.innerHTML = html;
        tooltip.classList.add("visible");
        moveTooltip(event);
    }

    function moveTooltip(event) {
        const offset = 16;
        const rect = tooltip.getBoundingClientRect();
        const left = Math.min(event.clientX + offset, window.innerWidth - rect.width - offset);
        const top = Math.min(event.clientY + offset, window.innerHeight - rect.height - offset);
        tooltip.style.left = `${Math.max(offset, left)}px`;
        tooltip.style.top = `${Math.max(offset, top)}px`;
    }

    function hideTooltip() {
        tooltip.classList.remove("visible");
    }

    function renderBarChart(root, datasetKey, valueKey, unit) {
        if (!root) {
            return;
        }
        const rows = [...(dashboardData[datasetKey] || [])]
            .filter((item) => Number.isFinite(Number(item[valueKey])))
            .sort((a, b) => Number(b[valueKey]) - Number(a[valueKey]))
            .slice(0, 10);

        if (!rows.length) {
            root.innerHTML = `<div class="chart-empty">${root.dataset.empty || "Нет данных для графика"}</div>`;
            return;
        }

        const max = Math.max(...rows.map((item) => Number(item[valueKey]) || 0), 1);
        root.innerHTML = rows.map((item, index) => {
            const value = Number(item[valueKey]) || 0;
            const width = Math.max(2, (value / max) * 100);
            const color = palette[index % palette.length];
            const label = item.label || item.fullLabel || `#${index + 1}`;
            return `
                <button class="bar-row" type="button" data-index="${index}">
                    <span class="bar-rank">${index + 1}</span>
                    <span class="bar-label" title="${item.fullLabel || label}">${label}</span>
                    <span class="bar-track">
                        <span class="bar-fill" style="width:${width}%; background:${color}"></span>
                    </span>
                    <span class="bar-value">${formatNumber(value, unit)}</span>
                </button>
            `;
        }).join("");

        root.querySelectorAll(".bar-row").forEach((row) => {
            const item = rows[Number(row.dataset.index)];
            const html = detailFor(item, datasetKey, valueKey, unit);
            row.addEventListener("mouseenter", (event) => showTooltip(event, html));
            row.addEventListener("mousemove", moveTooltip);
            row.addEventListener("mouseleave", hideTooltip);
            row.addEventListener("focus", (event) => showTooltip(event, html));
            row.addEventListener("blur", hideTooltip);
        });
    }

    function activateButton(button) {
        const toolbar = button.closest(".chart-toolbar");
        const target = toolbar.dataset.chartTarget;
        toolbar.querySelectorAll(".chart-switch").forEach((item) => item.classList.remove("active"));
        button.classList.add("active");
        renderBarChart(
            chartRoots[target],
            button.dataset.dataset,
            button.dataset.value,
            button.dataset.unit || ""
        );
    }

    document.querySelectorAll(".chart-toolbar").forEach((toolbar) => {
        const firstButton = toolbar.querySelector(".chart-switch.active") || toolbar.querySelector(".chart-switch");
        toolbar.querySelectorAll(".chart-switch").forEach((button) => {
            button.addEventListener("click", () => activateButton(button));
        });
        if (firstButton) {
            activateButton(firstButton);
        }
    });
})();
