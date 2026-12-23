(function () {
  "use strict";

  var STATUS_KEYS = ["IN_USE", "AVAILABLE", "MAINTENANCE", "RETIRED"];
  var CAT_KEYS = ["Laptop", "Workstation", "Network", "Server", "Monitor", "Security"];

  var LOCAL_FALLBACK_INFRA = {
    vpc_name: "Local-Preview",
    environment: "Local",
    infra: {
      vpc_name: "Local-Preview",
      vpc_id: "vpc-local-preview",
      public_subnet_name: "local-public-subnet",
      private_subnet_name: "local-private-subnet",
      instance_type: "local-python",
      az: "localhost"
    }
  };

  var SEED_LOCATION_VI = {
    "Floor 3 - Desk A12": "Tầng 3 • Bàn A12",
    "Floor 4 - SOC": "Tầng 4 • Phòng SOC",
    "Server Rack R2": "Tủ máy chủ R2",
    "Storage Room B": "Kho thiết bị B",
    "DC Zone A": "Trung tâm dữ liệu • Khu A",
    "Floor 2 - Cabinet": "Tầng 2 • Tủ thiết bị",
    "Floor 4 - Vault": "Tầng 4 • Kho bảo mật",
    "Warehouse C": "Kho lưu trữ C"
  };

  var SEED_NOTES_VI = {
    "Primary dev workstation": "Máy trạm lập trình chính",
    "Hardened endpoint": "Thiết bị đầu cuối đã tăng cường bảo mật",
    "Firmware upgrade pending": "Đang chờ nâng cấp firmware",
    "Ready for onboarding": "Sẵn sàng cấp phát nhân sự mới",
    "Internal monitoring host": "Máy chủ giám sát nội bộ",
    "Calibrated 4K display": "Màn hình 4K đã cân màu",
    "FIDO2 MFA hardware keys": "Bộ khóa phần cứng MFA FIDO2",
    "Scheduled for disposal": "Đã lên lịch thanh lý"
  };

  var I18N = {
    vi: {
      pageTitle: "Quản Lý Thiết Bị Nội Bộ — IT Asset Portal",
      title: "Quản Lý Thiết Bị Nội Bộ",
      sub: "Cổng Tài Sản IT • HTTPS 443 • SQLite WAL",
      infoBtn: "AWS & Zero-Trust",
      langBtn: "EN",
      langAria: "Chuyển sang tiếng Anh",
      refreshAria: "Làm mới trạng thái HTTPS 443 và danh sách thiết bị",
      ztHead: "Thông tin AWS VPC & Zero-Trust",
      ztSub: "Siêu dữ liệu từ /infra.json • Cập nhật qua Terraform user_data",
      badge443: "Chỉ mở Port 443",
      badge22: "Khóa Port 22",
      badgeSsm: "Quản lý qua SSM",
      infraLabels: {
        vpcId: "Mã VPC",
        vpcName: "Tên VPC / Môi trường",
        pubSub: "Public Subnet",
        privSub: "Private Subnet",
        inst: "Loại máy chủ",
        az: "Availability Zone",
        proxy: "Proxy ngược",
        blocked: "Cổng bị chặn"
      },
      dbSummary: "CSDL: ",
      kpiAria: "Thống kê thiết bị",
      kAll: "Tổng thiết bị",
      kAllHint: "Tất cả",
      kUse: "Đang sử dụng",
      kUseHint: "Đã cấp phát",
      kAvail: "Sẵn sàng",
      kAvailHint: "Trong kho",
      kMaint: "Bảo trì / Thanh lý",
      kMaintHint: "Cần xử lý",
      searchPh: "Tìm mã tài sản, tên thiết bị, phòng ban, người giữ, vị trí...",
      searchAria: "Tìm kiếm thiết bị",
      catAria: "Lọc theo loại",
      stAria: "Lọc theo trạng thái",
      allCat: "Tất cả loại",
      allSt: "Tất cả trạng thái",
      add: "Thêm thiết bị",
      editAria: "Sửa thiết bị ",
      delAria: "Xóa thiết bị ",
      statusAria: "Đổi trạng thái cho ",
      cancel: "Hủy",
      save: "Lưu thiết bị",
      delBtn: "Xóa thiết bị",
      closeAria: "Đóng hộp thoại",
      online: "HTTPS 443 Ổn định",
      checking: "Đang kiểm tra...",
      offline: "Mất kết nối 443",
      empty: "Không tìm thấy thiết bị phù hợp.",
      footerHint: "Nhấp thẻ KPI hoặc đổi trạng thái trực tiếp trên từng dòng",
      showingPrefix: "Hiển thị ",
      showingMid: " / ",
      showingSuffix: " thiết bị",
      confirmDelPrefix: "Bạn có chắc chắn muốn xóa thiết bị ",
      confirmDelSuffix: "? Thao tác này không thể hoàn tác.",
      saved: "Đã lưu thông tin thiết bị.",
      deleted: "Đã xóa thiết bị.",
      statusOk: "Đã cập nhật trạng thái: ",
      refreshed: "Đã đồng bộ dữ liệu & kiểm tra HTTPS 443",
      cols: ["Mã", "Thiết bị", "Loại", "Phòng ban", "Người giữ", "Trạng thái", "Vị trí", "Cập nhật", "Thao tác"],
      cat: {
        Laptop: "Laptop",
        Workstation: "Máy trạm",
        Network: "Thiết bị mạng",
        Server: "Máy chủ",
        Monitor: "Màn hình",
        Security: "Bảo mật"
      },
      st: {
        IN_USE: "Đang sử dụng",
        AVAILABLE: "Sẵn sàng",
        MAINTENANCE: "Bảo trì",
        RETIRED: "Thanh lý"
      },
      addTitle: "Thêm thiết bị mới",
      editTitle: "Cập nhật thiết bị",
      formSub: "Lưu trực tiếp vào cơ sở dữ liệu SQLite WAL qua HTTPS 443",
      delTitle: "Xác nhận xóa thiết bị",
      lbls: ["Mã tài sản *", "Tên thiết bị *", "Loại *", "Phòng ban *", "Người sử dụng", "Trạng thái *", "Vị trí", "Ghi chú"],
      phs: {
        code: "IT-009",
        name: "MacBook Pro 14 M3",
        dept: "Engineering",
        user: "Nguyễn Minh Anh",
        loc: "Tầng 3 • Bàn A12",
        notes: "Thông tin bổ sung hoặc trạng thái bảo mật..."
      },
      errLoad: "Không thể tải danh sách thiết bị.",
      errSave: "Không thể lưu thiết bị.",
      errDel: "Không thể xóa thiết bị.",
      errStatus: "Không thể cập nhật trạng thái."
    },
    en: {
      pageTitle: "Internal IT Asset Portal",
      title: "Internal IT Asset Portal",
      sub: "IT Asset Ops Portal • HTTPS 443 • SQLite WAL",
      infoBtn: "AWS & Zero-Trust",
      langBtn: "VI",
      langAria: "Switch to Vietnamese",
      refreshAria: "Refresh HTTPS 443 health and device inventory",
      ztHead: "AWS VPC & Zero-Trust Telemetry",
      ztSub: "Metadata from /infra.json • Injected via Terraform user_data",
      badge443: "Port 443 Only",
      badge22: "Port 22 Sealed",
      badgeSsm: "SSM Managed",
      infraLabels: {
        vpcId: "VPC ID",
        vpcName: "VPC / Environment",
        pubSub: "Public Subnet",
        privSub: "Private Subnet",
        inst: "Instance Type",
        az: "Availability Zone",
        proxy: "Reverse Proxy",
        blocked: "Blocked Ports"
      },
      dbSummary: "DB: ",
      kpiAria: "Asset summary metrics",
      kAll: "Total Assets",
      kAllHint: "All items",
      kUse: "In Use",
      kUseHint: "Assigned",
      kAvail: "Available",
      kAvailHint: "In stock",
      kMaint: "Maint. / Retired",
      kMaintHint: "Attention",
      searchPh: "Search asset code, device name, dept, assignee, location...",
      searchAria: "Search devices",
      catAria: "Filter by category",
      stAria: "Filter by status",
      allCat: "All categories",
      allSt: "All statuses",
      add: "Add Device",
      editAria: "Edit device ",
      delAria: "Delete device ",
      statusAria: "Change status for ",
      cancel: "Cancel",
      save: "Save Asset",
      delBtn: "Delete Asset",
      closeAria: "Close dialog",
      online: "HTTPS 443 OK",
      checking: "Checking...",
      offline: "API / 443 Offline",
      empty: "No matching assets found.",
      footerHint: "Click KPI cards or switch inline status dropdowns to update directly",
      showingPrefix: "Showing ",
      showingMid: " / ",
      showingSuffix: " assets",
      confirmDelPrefix: "Are you sure you want to delete device ",
      confirmDelSuffix: "? This action cannot be undone.",
      saved: "Device saved.",
      deleted: "Device deleted.",
      statusOk: "Status updated: ",
      refreshed: "Inventory synced & HTTPS 443 verified",
      cols: ["Code", "Device", "Category", "Department", "Assignee", "Status", "Location", "Updated", "Actions"],
      cat: {
        Laptop: "Laptop",
        Workstation: "Workstation",
        Network: "Network",
        Server: "Server",
        Monitor: "Monitor",
        Security: "Security"
      },
      st: {
        IN_USE: "In Use",
        AVAILABLE: "Available",
        MAINTENANCE: "Maintenance",
        RETIRED: "Retired"
      },
      addTitle: "Add New Asset",
      editTitle: "Edit Asset",
      formSub: "Persisted directly to SQLite WAL over HTTPS 443",
      delTitle: "Confirm Delete",
      lbls: ["Asset Code *", "Device Name *", "Category *", "Department *", "Assignee", "Status *", "Location", "Notes"],
      phs: {
        code: "IT-009",
        name: "MacBook Pro 14 M3",
        dept: "Engineering",
        user: "Alex Nguyen",
        loc: "Floor 3 - Desk A12",
        notes: "Additional notes or security posture..."
      },
      errLoad: "Failed to load devices.",
      errSave: "Failed to save device.",
      errDel: "Failed to delete device.",
      errStatus: "Failed to update status."
    }
  };

  function readStoredLang() {
    try {
      var stored = localStorage.getItem("ops_lang");
      if (stored && I18N[stored]) {
        return stored;
      }
    } catch (_err) {
      return "vi";
    }
    return "vi";
  }

  function saveStoredLang(value) {
    try {
      localStorage.setItem("ops_lang", value);
    } catch (_err) {
      return;
    }
  }

  var lang = readStoredLang();
  var infraMeta = LOCAL_FALLBACK_INFRA;
  var rowsCache = [];
  var summaryCache = { total: 0, IN_USE: 0, AVAILABLE: 0, MAINTENANCE: 0, RETIRED: 0 };
  var activeKpiFilter = "";
  var healthStatus = "checking";
  var lastLatencyMs = null;
  var lastDbInfo = null;
  var lastServerUtcIso = "";
  var serverClockOffsetMs = 0;
  var delTarget = null;
  var searchTimer = null;
  var toastTimer = null;

  function esc(val) {
    return String(val == null ? "" : val).replace(/[&<>"']/g, function (ch) {
      return {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
      }[ch];
    });
  }

  function pad2(num) {
    return String(num).padStart(2, "0");
  }

  function formatTimestamp(iso) {
    if (!iso) {
      return "—";
    }
    return String(iso).slice(0, 16).replace("T", " ");
  }

  function formatSeedLocation(raw) {
    if (!raw) {
      return "—";
    }
    if (lang === "vi" && Object.prototype.hasOwnProperty.call(SEED_LOCATION_VI, raw)) {
      return SEED_LOCATION_VI[raw];
    }
    return raw;
  }

  function formatSeedNotes(raw) {
    if (!raw) {
      return "—";
    }
    if (lang === "vi" && Object.prototype.hasOwnProperty.call(SEED_NOTES_VI, raw)) {
      return SEED_NOTES_VI[raw];
    }
    return raw;
  }

  function categoryLabel(raw) {
    var d = I18N[lang];
    return d.cat[raw] || raw;
  }

  function statusLabel(raw) {
    var d = I18N[lang];
    return d.st[raw] || raw;
  }

  function updateClock() {
    var now = new Date(Date.now() + serverClockOffsetMs);
    var el = document.getElementById("hClock");
    if (!el) {
      return;
    }
    el.textContent = "UTC " + pad2(now.getUTCHours()) + ":" + pad2(now.getUTCMinutes()) + ":" + pad2(now.getUTCSeconds());
    if (lastServerUtcIso) {
      el.title = lastServerUtcIso;
    }
  }

  function showToast(msg, isErr) {
    var el = document.getElementById("toast");
    var icon = document.getElementById("toastIcon");
    var text = document.getElementById("toastMsg");
    text.textContent = msg;
    if (isErr) {
      icon.innerHTML = '<path d="M12 9v4m0 4h.01M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z"></path>';
    } else {
      icon.innerHTML = '<circle cx="12" cy="12" r="9"></circle><path d="m9 12 2 2 4-4"></path>';
    }
    el.className = "toast show" + (isErr ? " err" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      el.className = "toast";
    }, 2800);
  }

  function openModal(id) {
    var el = document.getElementById(id);
    el.classList.add("open");
    el.setAttribute("aria-hidden", "false");
  }

  function closeModal(id) {
    var el = document.getElementById(id);
    el.classList.remove("open");
    el.setAttribute("aria-hidden", "true");
  }

  function renderHealthState() {
    var d = I18N[lang];
    var pill = document.getElementById("healthPill");
    var dot = document.getElementById("hDot");
    var state = document.getElementById("hState");
    var lat = document.getElementById("hLat");

    if (healthStatus === "ok") {
      pill.className = "health-pill";
      dot.className = "pulse-dot is-ok";
      state.className = "health-state";
      state.textContent = d.online;
      lat.textContent = lastLatencyMs == null ? "-- ms" : lastLatencyMs + " ms";
    } else if (healthStatus === "bad") {
      pill.className = "health-pill is-bad";
      dot.className = "pulse-dot is-bad";
      state.className = "health-state is-bad";
      state.textContent = d.offline;
      lat.textContent = "-- ms";
    } else {
      pill.className = "health-pill is-checking";
      dot.className = "pulse-dot is-checking";
      state.className = "health-state is-checking";
      state.textContent = d.checking;
    }

    if (lastDbInfo) {
      pill.title = d.dbSummary + lastDbInfo.count + " (" + lastDbInfo.engine + ")";
    }
  }

  function renderInfra() {
    var d = I18N[lang];
    var lbl = d.infraLabels;
    var info = infraMeta.infra || {};
    var envLabel = infraMeta.environment || "-";
    var vpcLabel = infraMeta.vpc_name || info.vpc_name || "-";
    var vpcComposite = vpcLabel + " • " + envLabel;
    var instText = info.instance_type || "-";
    if (lastDbInfo && lastDbInfo.engine) {
      instText = instText + " • " + lastDbInfo.engine;
    }

    var pairs = [
      { label: lbl.vpcName, value: vpcComposite, blocked: false },
      { label: lbl.vpcId, value: info.vpc_id || "-", blocked: false },
      { label: lbl.pubSub, value: info.public_subnet_name || "-", blocked: false },
      { label: lbl.privSub, value: info.private_subnet_name || "-", blocked: false },
      { label: lbl.inst, value: instText, blocked: false },
      { label: lbl.az, value: info.az || "-", blocked: false },
      { label: lbl.proxy, value: "Apache 443 -> :8000", blocked: false },
      { label: lbl.blocked, value: "22, 80, 3306, 3389", blocked: true }
    ];

    document.getElementById("infraGrid").innerHTML = pairs.map(function (item) {
      var cls = item.blocked ? "infra-item is-blocked" : "infra-item";
      return (
        '<div class="' + cls + '">' +
        "<span>" + esc(item.label) + "</span>" +
        '<strong class="mono">' + esc(item.value) + "</strong>" +
        "</div>"
      );
    }).join("");
  }

  function populateSelects() {
    var d = I18N[lang];
    var catSel = document.getElementById("catSel");
    var stSel = document.getElementById("stSel");
    var fCat = document.getElementById("fCat");
    var fStatus = document.getElementById("fStatus");

    var prevCat = catSel.value;
    var prevSt = stSel.value;
    var prevFCat = fCat.value || "Laptop";
    var prevFStatus = fStatus.value || "AVAILABLE";

    catSel.innerHTML =
      '<option value="">' + esc(d.allCat) + "</option>" +
      CAT_KEYS.map(function (k) {
        return '<option value="' + esc(k) + '">' + esc(d.cat[k]) + "</option>";
      }).join("");
    catSel.value = prevCat;

    stSel.innerHTML =
      '<option value="">' + esc(d.allSt) + "</option>" +
      STATUS_KEYS.map(function (k) {
        return '<option value="' + esc(k) + '">' + esc(d.st[k]) + "</option>";
      }).join("");
    stSel.value = prevSt;

    fCat.innerHTML = CAT_KEYS.map(function (k) {
      return '<option value="' + esc(k) + '">' + esc(d.cat[k]) + "</option>";
    }).join("");
    fCat.value = prevFCat;

    fStatus.innerHTML = STATUS_KEYS.map(function (k) {
      return '<option value="' + esc(k) + '">' + esc(d.st[k]) + "</option>";
    }).join("");
    fStatus.value = prevFStatus;
  }

  function renderKpis() {
    var s = summaryCache || {};
    document.getElementById("vTotal").textContent = String(s.total || 0);
    document.getElementById("vUse").textContent = String(s.IN_USE || 0);
    document.getElementById("vAvail").textContent = String(s.AVAILABLE || 0);
    document.getElementById("vMaint").textContent = String((s.MAINTENANCE || 0) + (s.RETIRED || 0));
  }

  function getDisplayedRows() {
    var dropdownSt = document.getElementById("stSel").value;
    if (activeKpiFilter === "ATTENTION" && !dropdownSt) {
      return rowsCache.filter(function (row) {
        return row.status === "MAINTENANCE" || row.status === "RETIRED";
      });
    }
    return rowsCache;
  }

  function renderRows() {
    var d = I18N[lang];
    var tbody = document.getElementById("tbody");
    var visibleRows = getDisplayedRows();
    var totalCount = summaryCache && typeof summaryCache.total === "number" ? summaryCache.total : rowsCache.length;

    document.getElementById("rowCount").textContent =
      d.showingPrefix + visibleRows.length + d.showingMid + totalCount + d.showingSuffix;

    if (!visibleRows.length) {
      tbody.innerHTML =
        '<tr><td colspan="9" class="empty-cell">' +
        '<div class="empty-inner">' +
        '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" aria-hidden="true">' +
        '<circle cx="11" cy="11" r="8"></circle><path d="m21 21-4.3-4.3"></path>' +
        "</svg>" +
        "<span>" + esc(d.empty) + "</span>" +
        "</div></td></tr>";
      return;
    }

    tbody.innerHTML = visibleRows.map(function (row) {
      var id = Number(row.id);
      var codeText = esc(row.asset_code);
      var opts = STATUS_KEYS.map(function (stKey) {
        var selected = row.status === stKey ? " selected" : "";
        return '<option value="' + esc(stKey) + '"' + selected + ">" + esc(d.st[stKey]) + "</option>";
      }).join("");
      var noteDisplay = formatSeedNotes(row.notes);
      var locDisplay = formatSeedLocation(row.location);
      var editLbl = d.editAria + row.asset_code;
      var delLbl = d.delAria + row.asset_code;
      var statusLbl = d.statusAria + row.asset_code;

      return (
        "<tr>" +
        '<td class="mono cell-code">' + codeText + "</td>" +
        "<td>" +
        '<div class="cell-name">' + esc(row.name) + "</div>" +
        '<div class="cell-note">' + esc(noteDisplay) + "</div>" +
        "</td>" +
        '<td><span class="cat-chip">' + esc(categoryLabel(row.category)) + "</span></td>" +
        '<td class="cell-dim">' + esc(row.department) + "</td>" +
        '<td class="cell-dim">' + esc(row.assignee || "—") + "</td>" +
        "<td>" +
        '<select class="inline-status focus-ring st-' + esc(row.status) + '" data-action="status" data-id="' + id + '" aria-label="' + esc(statusLbl) + '">' +
        opts +
        "</select>" +
        "</td>" +
        '<td class="cell-dim">' + esc(locDisplay) + "</td>" +
        '<td class="mono cell-time" title="' + esc(row.updated_at || "") + '">' + esc(formatTimestamp(row.updated_at)) + "</td>" +
        '<td class="col-actions">' +
        '<div class="row-actions">' +
        '<button type="button" class="icon-btn icon-btn-row focus-ring" data-action="edit" data-id="' + id + '" aria-label="' + esc(editLbl) + '" title="' + esc(editLbl) + '">' +
        '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<path d="M12 20h9"></path><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"></path>' +
        "</svg></button>" +
        '<button type="button" class="icon-btn icon-btn-row icon-btn-delete focus-ring" data-action="delete" data-id="' + id + '" aria-label="' + esc(delLbl) + '" title="' + esc(delLbl) + '">' +
        '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"></path>' +
        "</svg></button>" +
        "</div></td>" +
        "</tr>"
      );
    }).join("");
  }

  function applyLang() {
    var d = I18N[lang];
    document.documentElement.lang = lang;
    document.title = d.pageTitle;

    document.getElementById("tTitle").textContent = d.title;
    document.getElementById("tSub").textContent = d.sub;
    document.getElementById("tInfoBtn").textContent = d.infoBtn;

    var langBtn = document.getElementById("langBtn");
    langBtn.textContent = d.langBtn;
    langBtn.setAttribute("aria-label", d.langAria);
    langBtn.title = d.langAria;

    var probeBtn = document.getElementById("probeBtn");
    probeBtn.setAttribute("aria-label", d.refreshAria);
    probeBtn.title = d.refreshAria;

    document.getElementById("tZtHead").textContent = d.ztHead;
    document.getElementById("tZtSub").textContent = d.ztSub;
    document.getElementById("badge443").textContent = d.badge443;
    document.getElementById("badge22").textContent = d.badge22;
    document.getElementById("badgeSsm").textContent = d.badgeSsm;

    document.getElementById("kpiSection").setAttribute("aria-label", d.kpiAria);
    document.getElementById("kAll").textContent = d.kAll;
    document.getElementById("kAllHint").textContent = d.kAllHint;
    document.getElementById("kUse").textContent = d.kUse;
    document.getElementById("kUseHint").textContent = d.kUseHint;
    document.getElementById("kAvail").textContent = d.kAvail;
    document.getElementById("kAvailHint").textContent = d.kAvailHint;
    document.getElementById("kMaint").textContent = d.kMaint;
    document.getElementById("kMaintHint").textContent = d.kMaintHint;

    var qInput = document.getElementById("qInput");
    qInput.placeholder = d.searchPh;
    qInput.setAttribute("aria-label", d.searchAria);
    document.getElementById("catSel").setAttribute("aria-label", d.catAria);
    document.getElementById("stSel").setAttribute("aria-label", d.stAria);
    document.getElementById("tAdd").textContent = d.add;
    document.getElementById("footerHint").textContent = d.footerHint;

    document.getElementById("theadRow").innerHTML = d.cols.map(function (col, idx) {
      var cls = idx === d.cols.length - 1 ? ' class="col-actions"' : "";
      return "<th" + cls + ">" + esc(col) + "</th>";
    }).join("");

    document.getElementById("formSub").textContent = d.formSub;
    document.getElementById("tCancel").textContent = d.cancel;
    document.getElementById("tSave").textContent = d.save;
    document.getElementById("delTitle").textContent = d.delTitle;
    document.getElementById("tDelCancel").textContent = d.cancel;
    document.getElementById("tDelOk").textContent = d.delBtn;

    var closeModalBtn = document.getElementById("closeModalBtn");
    closeModalBtn.setAttribute("aria-label", d.closeAria);
    closeModalBtn.title = d.closeAria;

    var closeDelBtn = document.getElementById("closeDelBtn");
    closeDelBtn.setAttribute("aria-label", d.closeAria);
    closeDelBtn.title = d.closeAria;

    var labelIds = ["lCode", "lName", "lCat", "lDept", "lUser", "lStatus", "lLoc", "lNotes"];
    labelIds.forEach(function (id, idx) {
      document.getElementById(id).textContent = d.lbls[idx];
    });

    document.getElementById("fCode").placeholder = d.phs.code;
    document.getElementById("fName").placeholder = d.phs.name;
    document.getElementById("fDept").placeholder = d.phs.dept;
    document.getElementById("fUser").placeholder = d.phs.user;
    document.getElementById("fLoc").placeholder = d.phs.loc;
    document.getElementById("fNotes").placeholder = d.phs.notes;

    if (document.getElementById("formModal").classList.contains("open")) {
      document.getElementById("formTitle").textContent = document.getElementById("fId").value ? d.editTitle : d.addTitle;
    }
    if (document.getElementById("delModal").classList.contains("open") && delTarget) {
      document.getElementById("delMsg").textContent =
        d.confirmDelPrefix + delTarget.asset_code + " (" + delTarget.name + ")" + d.confirmDelSuffix;
    }

    populateSelects();
    renderHealthState();
    renderInfra();
    renderKpis();
    renderRows();
  }

  async function loadInfra() {
    try {
      var resp = await fetch("/infra.json?t=" + Date.now(), { cache: "no-store" });
      if (!resp.ok) {
        return;
      }
      var data = await resp.json();
      if (data && typeof data === "object") {
        infraMeta = data;
      }
    } catch (_err) {
      infraMeta = LOCAL_FALLBACK_INFRA;
    }
    renderInfra();
  }

  async function checkHealth() {
    var t0 = performance.now();
    try {
      var resp = await fetch("/api/health?t=" + Date.now(), { cache: "no-store" });
      if (!resp.ok) {
        throw new Error("HTTP " + resp.status);
      }
      var data = await resp.json();
      lastLatencyMs = Math.round(performance.now() - t0);
      healthStatus = "ok";
      lastDbInfo = {
        count: data.device_count,
        engine: data.db_engine || "sqlite3-wal"
      };
      if (data.server_time_utc) {
        lastServerUtcIso = data.server_time_utc;
        var parsedMs = Date.parse(data.server_time_utc);
        if (!isNaN(parsedMs)) {
          serverClockOffsetMs = parsedMs - Date.now();
        }
      }
      renderHealthState();
      renderInfra();
      updateClock();
    } catch (_err) {
      healthStatus = "bad";
      lastLatencyMs = null;
      renderHealthState();
    }
  }

  async function loadDevices() {
    var params = new URLSearchParams();
    var q = document.getElementById("qInput").value.trim();
    var cat = document.getElementById("catSel").value;
    var st = document.getElementById("stSel").value;
    if (q) {
      params.set("q", q);
    }
    if (cat) {
      params.set("category", cat);
    }
    if (st) {
      params.set("status", st);
    }
    params.set("t", String(Date.now()));
    try {
      var resp = await fetch("/api/devices?" + params.toString(), { cache: "no-store" });
      var data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || I18N[lang].errLoad);
      }
      rowsCache = data.items || [];
      summaryCache = data.summary || { total: 0, IN_USE: 0, AVAILABLE: 0, MAINTENANCE: 0, RETIRED: 0 };
      renderKpis();
      renderRows();
    } catch (err) {
      showToast(err && err.message ? err.message : I18N[lang].errLoad, true);
    }
  }

  async function refreshAll(manual) {
    var icon = document.getElementById("probeIcon");
    if (manual) {
      icon.classList.add("is-spinning");
    }
    try {
      await Promise.all([checkHealth(), loadDevices()]);
      if (manual && healthStatus === "ok") {
        showToast(I18N[lang].refreshed, false);
      }
    } finally {
      if (manual) {
        setTimeout(function () {
          icon.classList.remove("is-spinning");
        }, 250);
      }
    }
  }

  async function quickStatus(id, status) {
    try {
      var resp = await fetch("/api/devices/" + id, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: status })
      });
      var data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || I18N[lang].errStatus);
      }
      showToast(I18N[lang].statusOk + statusLabel(status), false);
      await refreshAll(false);
    } catch (err) {
      showToast(err && err.message ? err.message : I18N[lang].errStatus, true);
      await loadDevices();
    }
  }

  function openForm(id) {
    var d = I18N[lang];
    var row = id ? rowsCache.find(function (x) { return x.id === id; }) : null;
    document.getElementById("formTitle").textContent = row ? d.editTitle : d.addTitle;
    document.getElementById("fId").value = row ? String(row.id) : "";
    document.getElementById("fCode").value = row ? row.asset_code : "";
    document.getElementById("fName").value = row ? row.name : "";
    document.getElementById("fCat").value = row ? row.category : "Laptop";
    document.getElementById("fDept").value = row ? row.department : "";
    document.getElementById("fUser").value = row ? row.assignee : "";
    document.getElementById("fStatus").value = row ? row.status : "AVAILABLE";
    document.getElementById("fLoc").value = row ? row.location : "";
    document.getElementById("fNotes").value = row ? row.notes : "";
    openModal("formModal");
    document.getElementById("fCode").focus();
  }

  async function saveDevice(ev) {
    ev.preventDefault();
    var id = document.getElementById("fId").value;
    var body = {
      asset_code: document.getElementById("fCode").value.trim(),
      name: document.getElementById("fName").value.trim(),
      category: document.getElementById("fCat").value,
      department: document.getElementById("fDept").value.trim(),
      assignee: document.getElementById("fUser").value.trim(),
      status: document.getElementById("fStatus").value,
      location: document.getElementById("fLoc").value.trim(),
      notes: document.getElementById("fNotes").value.trim()
    };
    try {
      var resp = await fetch(id ? "/api/devices/" + id : "/api/devices", {
        method: id ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      });
      var data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || I18N[lang].errSave);
      }
      closeModal("formModal");
      showToast(I18N[lang].saved, false);
      await refreshAll(false);
    } catch (err) {
      showToast(err && err.message ? err.message : I18N[lang].errSave, true);
    }
  }

  function askDelete(id) {
    var d = I18N[lang];
    var row = rowsCache.find(function (x) { return x.id === id; });
    if (!row) {
      return;
    }
    delTarget = row;
    document.getElementById("delMsg").textContent =
      d.confirmDelPrefix + row.asset_code + " (" + row.name + ")" + d.confirmDelSuffix;
    openModal("delModal");
    document.getElementById("tDelCancel").focus();
  }

  async function confirmDelete() {
    if (!delTarget) {
      return;
    }
    try {
      var resp = await fetch("/api/devices/" + delTarget.id, { method: "DELETE" });
      var data = await resp.json();
      if (!resp.ok) {
        throw new Error(data.error || I18N[lang].errDel);
      }
      closeModal("delModal");
      delTarget = null;
      showToast(I18N[lang].deleted, false);
      await refreshAll(false);
    } catch (err) {
      showToast(err && err.message ? err.message : I18N[lang].errDel, true);
    }
  }

  function syncKpiHighlight(key) {
    document.querySelectorAll(".kpi-card").forEach(function (card) {
      card.classList.toggle("active", (card.getAttribute("data-st") || "") === key);
    });
  }

  function bindEvents() {
    document.getElementById("infoToggleBtn").addEventListener("click", function () {
      var drawer = document.getElementById("infraDrawer");
      var isOpen = drawer.classList.toggle("open");
      drawer.setAttribute("aria-hidden", String(!isOpen));
      document.getElementById("infoToggleBtn").setAttribute("aria-expanded", String(isOpen));
      document.getElementById("drawerChevron").classList.toggle("is-open", isOpen);
    });

    document.getElementById("langBtn").addEventListener("click", function () {
      lang = lang === "vi" ? "en" : "vi";
      saveStoredLang(lang);
      applyLang();
    });

    document.getElementById("probeBtn").addEventListener("click", function () {
      refreshAll(true);
    });

    document.getElementById("addBtn").addEventListener("click", function () {
      openForm(null);
    });

    document.getElementById("closeModalBtn").addEventListener("click", function () {
      closeModal("formModal");
    });

    document.getElementById("tCancel").addEventListener("click", function () {
      closeModal("formModal");
    });

    document.getElementById("closeDelBtn").addEventListener("click", function () {
      closeModal("delModal");
    });

    document.getElementById("tDelCancel").addEventListener("click", function () {
      closeModal("delModal");
    });

    document.getElementById("tDelOk").addEventListener("click", confirmDelete);
    document.getElementById("deviceForm").addEventListener("submit", saveDevice);

    document.getElementById("formModal").addEventListener("click", function (ev) {
      if (ev.target === ev.currentTarget) {
        closeModal("formModal");
      }
    });

    document.getElementById("delModal").addEventListener("click", function (ev) {
      if (ev.target === ev.currentTarget) {
        closeModal("delModal");
      }
    });

    window.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") {
        closeModal("formModal");
        closeModal("delModal");
      }
    });

    document.getElementById("qInput").addEventListener("input", function () {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(loadDevices, 200);
    });

    document.getElementById("catSel").addEventListener("change", loadDevices);

    document.getElementById("stSel").addEventListener("change", function (ev) {
      var val = ev.target.value;
      if (val === "MAINTENANCE" || val === "RETIRED") {
        activeKpiFilter = "ATTENTION";
      } else {
        activeKpiFilter = val;
      }
      syncKpiHighlight(activeKpiFilter);
      loadDevices();
    });

    document.querySelectorAll(".kpi-card").forEach(function (card) {
      card.addEventListener("click", function () {
        var st = card.getAttribute("data-st") || "";
        activeKpiFilter = st;
        document.getElementById("stSel").value = st === "ATTENTION" ? "" : st;
        syncKpiHighlight(st);
        loadDevices();
      });
    });

    document.getElementById("tbody").addEventListener("change", function (ev) {
      if (ev.target.getAttribute("data-action") === "status") {
        quickStatus(Number(ev.target.getAttribute("data-id")), ev.target.value);
      }
    });

    document.getElementById("tbody").addEventListener("click", function (ev) {
      var btn = ev.target.closest("button[data-action]");
      if (!btn) {
        return;
      }
      var id = Number(btn.getAttribute("data-id"));
      var action = btn.getAttribute("data-action");
      if (action === "edit") {
        openForm(id);
      } else if (action === "delete") {
        askDelete(id);
      }
    });
  }

  applyLang();
  bindEvents();
  updateClock();
  setInterval(updateClock, 1000);
  loadInfra();
  refreshAll(false);
})();
