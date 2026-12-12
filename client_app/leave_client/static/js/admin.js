/* Admin dashboard: filter all requests, decide pending ones, view history. */
(function ($, App) {
  "use strict";
  var $list = $("#requestList");
  var decisionModal = new bootstrap.Modal(document.getElementById("decisionModal"));
  var historyModal = new bootstrap.Modal(document.getElementById("historyModal"));
  var leavesById = {};
  var currentLeaveId = null;
  var deciding = false;

  function renderRow(leave, opts) {
    opts = opts || {};
    var $main = $("<div>").addClass("request-main");
    if (opts.showName !== false) {
      $main.append($("<h3>").text(leave.employee_name + ": " + leave.leave_type + " leave"));
    } else {
      $main.append($("<h3>").text(leave.leave_type + " leave"));
    }
    $main.append($("<p>").addClass("request-meta").text(App.dateRange(leave) + ", request #" + leave.id))
      .append($("<p>").addClass("request-reason").text(leave.reason));
    if (leave.admin_comment) {
      $main.append($("<p>").addClass("request-comment").text("Comment: " + leave.admin_comment));
    }
    var $side = $("<div>").addClass("request-side").append(App.statusBadge(leave.status));
    if (leave.status === "Pending" && opts.actions !== false) {
      $side.append($("<div>").addClass("request-actions").append(
        $("<button>").attr("type", "button").addClass("btn btn-sm btn-primary js-decide")
          .attr("data-id", leave.id).text("Decide")));
    }
    return $("<li>").addClass("request-row" + (opts.highlight ? " just-changed" : ""))
      .append(App.calendarChip(leave.start_date)).append($main).append($side);
  }

  function currentFilters() {
    var params = {};
    $.each($("#filterForm").serializeArray(), function (_i, field) {
      if (field.value) { params[field.name] = field.value; }
    });
    return params;
  }

  function loadSummary() { App.api("GET", "/ajax/leaves/summary").done(App.renderSummary); }

  function loadList(highlightId) {
    var $btn = $("#applyFilters");
    var filters = currentFilters();
    if (filters.from_date && filters.to_date && filters.to_date < filters.from_date) {
      App.showAlert($("#listError"), "'To' date cannot be before 'From' date.");
      return;
    }
    $("#listLoading").removeClass("d-none");
    App.hideAlert($("#listError"));
    App.setBusy($btn, true, "Loading…");
    App.api("GET", "/ajax/leaves?" + $.param(filters)).done(function (res, _s, xhr) {
      leavesById = {};
      $list.empty();
      $.each(res.items, function (_i, leave) {
        leavesById[leave.id] = leave;
        $list.append(renderRow(leave, { highlight: leave.id === highlightId }));
      });
      $("#emptyNote").toggleClass("d-none", res.items.length > 0);
      App.showCache(xhr);
    }).fail(function (xhr) {
      App.showAlert($("#listError"), App.errorMessage(xhr, "Could not load requests."));
    }).always(function () {
      $("#listLoading").addClass("d-none");
      App.setBusy($btn, false);
    });
  }

  function loadEmployees() {
    App.api("GET", "/ajax/employees").done(function (res) {
      var $people = $("#employeeList").empty();
      var $select = $("#f_employee");
      $select.find("option:not(:first)").remove();
      $.each(res.items, function (_i, emp) {
        $select.append($("<option>").val(emp.id).text(emp.full_name));
        $people.append($("<li>")
          .append($("<span>").addClass("who").text(emp.full_name)
            .append($("<small>").text(emp.request_count + (emp.request_count === 1 ? " request" : " requests"))))
          .append($("<button>").attr("type", "button").addClass("btn btn-sm btn-outline-secondary js-history")
            .attr("data-id", emp.id).text("History")));
      });
      if (!res.items.length) { $people.append($("<li>").text("No employees yet.")); }
    });
  }

  // Filters
  $("#filterForm").on("submit", function (event) { event.preventDefault(); loadList(); });
  $("#clearFilters").on("click", function () {
    $("#filterForm")[0].reset();
    $("#f_status").val("");
    loadList();
  });

  // Decision
  $list.on("click", ".js-decide", function () {
    var leave = leavesById[$(this).data("id")];
    if (!leave) { return; }
    currentLeaveId = leave.id;
    var $facts = $("#decisionFacts").empty();
    $.each([["Employee", leave.employee_name], ["Type", leave.leave_type],
            ["Dates", App.dateRange(leave)], ["Reason", leave.reason]], function (_i, pair) {
      $facts.append($("<dt>").text(pair[0])).append($("<dd>").text(pair[1]));
    });
    $("#adminComment").val("").removeClass("is-invalid");
    App.hideAlert($("#decisionAlert"));
    decisionModal.show();
  });

  $("#decisionModal").on("click", "[data-decision]", function () {
    if (deciding || currentLeaveId === null) { return; }
    var $btn = $(this), status = $btn.data("decision");
    var $buttons = $("#decisionModal [data-decision]");
    deciding = true;
    $buttons.prop("disabled", true);
    App.setBusy($btn, true, status === "Approved" ? "Approving…" : "Rejecting…");
    App.api("PATCH", "/ajax/leaves/" + encodeURIComponent(currentLeaveId) + "/decision",
      { status: status, admin_comment: $.trim($("#adminComment").val()) }
    ).done(function (res) {
      decisionModal.hide();
      App.toast("Request #" + res.leave.id + " " + res.leave.status.toLowerCase() + ".");
      loadList(res.leave.id);
      loadSummary();
      loadEmployees();
    }).fail(function (xhr) {
      App.showAlert($("#decisionAlert"), App.errorMessage(xhr, "Could not save the decision."));
      var details = xhr.responseJSON && xhr.responseJSON.details;
      if (details && details.admin_comment) {
        $("#adminComment").addClass("is-invalid").siblings(".invalid-feedback").text(details.admin_comment);
      }
      if (xhr.status === 409) { loadList(); loadSummary(); }
    }).always(function () {
      deciding = false;
      App.setBusy($btn, false);
      $buttons.prop("disabled", false);
    });
  });

  // History
  $("#employeeList").on("click", ".js-history", function () {
    var id = $(this).data("id");
    $("#historyList").empty();
    $("#historyEmpty").addClass("d-none");
    $("#historyLoading").removeClass("d-none");
    $("#historyTitle").text("Request history");
    historyModal.show();
    App.api("GET", "/ajax/employees/" + encodeURIComponent(id) + "/leaves").done(function (res) {
      $("#historyTitle").text("Request history: " + res.employee.full_name);
      $.each(res.items, function (_i, leave) {
        $("#historyList").append(renderRow(leave, { showName: false, actions: false }));
      });
      $("#historyEmpty").toggleClass("d-none", res.items.length > 0);
    }).fail(function (xhr) {
      $("#historyList").append($("<li>").addClass("text-danger").text(App.errorMessage(xhr)));
    }).always(function () { $("#historyLoading").addClass("d-none"); });
  });

  loadList();
  loadSummary();
  loadEmployees();
})(jQuery, window.App);
