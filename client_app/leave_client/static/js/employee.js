/* Employee dashboard: create, list, edit and cancel own requests via AJAX. */
(function ($, App) {
  "use strict";
  var FIELDS = ["leave_type", "start_date", "end_date", "reason"];
  var $list = $("#requestList"), $form = $("#leaveForm"), $submit = $("#submitBtn");
  var editModal = new bootstrap.Modal(document.getElementById("editModal"));
  var leavesById = {};
  var submitting = false;

  function checkDates($f, data) {
    if (data.start_date && data.end_date && data.end_date < data.start_date) {
      App.showFieldErrors($f, { end_date: "Last day cannot be before the first day." });
      return false;
    }
    return true;
  }

  function loadSummary() {
    App.api("GET", "/ajax/leaves/summary").done(App.renderSummary);
  }

  function renderRow(leave, highlight) {
    var $main = $("<div>").addClass("request-main")
      .append($("<h3>").text(leave.leave_type + " leave"))
      .append($("<p>").addClass("request-meta").text(App.dateRange(leave) + ", request #" + leave.id))
      .append($("<p>").addClass("request-reason").text(leave.reason));
    if (leave.admin_comment) {
      $main.append($("<p>").addClass("request-comment").text("Admin: " + leave.admin_comment));
    }
    var $side = $("<div>").addClass("request-side").append(App.statusBadge(leave.status));
    if (leave.status === "Pending") {
      $side.append($("<div>").addClass("request-actions")
        .append($("<button>").attr("type", "button").addClass("btn btn-sm btn-outline-secondary js-edit")
          .attr("data-id", leave.id).text("Edit"))
        .append($("<button>").attr("type", "button").addClass("btn btn-sm btn-outline-danger js-cancel")
          .attr("data-id", leave.id).text("Cancel request")));
    }
    return $("<li>").addClass("request-row" + (highlight ? " just-changed" : ""))
      .append(App.calendarChip(leave.start_date)).append($main).append($side);
  }

  function loadList(highlightId) {
    var params = $("#statusFilter").val() ? "?status=" + encodeURIComponent($("#statusFilter").val()) : "";
    $("#listLoading").removeClass("d-none");
    App.hideAlert($("#listError"));
    App.api("GET", "/ajax/leaves" + params).done(function (res, _s, xhr) {
      leavesById = {};
      $list.empty();
      $.each(res.items, function (_i, leave) {
        leavesById[leave.id] = leave;
        $list.append(renderRow(leave, leave.id === highlightId));
      });
      $("#emptyNote").toggleClass("d-none", res.items.length > 0);
      App.showCache(xhr);
    }).fail(function (xhr) {
      App.showAlert($("#listError"), App.errorMessage(xhr, "Could not load your requests."));
    }).always(function () { $("#listLoading").addClass("d-none"); });
  }

  function refresh(highlightId) { loadList(highlightId); loadSummary(); }

  // Create
  $form.on("submit", function (event) {
    event.preventDefault();
    if (submitting) { return; }  // no duplicate submissions
    App.clearFieldErrors($form);
    App.hideAlert($("#formAlert"));
    var data = App.formToObject($form, FIELDS);
    if (!checkDates($form, data)) { return; }
    submitting = true;
    App.setBusy($submit, true, "Submitting…");
    App.api("POST", "/ajax/leaves", data).done(function (res) {
      $form[0].reset();
      App.toast("Request submitted. It is now waiting for a decision.");
      refresh(res.leave.id);
    }).fail(function (xhr) {
      App.showAlert($("#formAlert"), App.errorMessage(xhr, "Could not submit the request."));
      App.showFieldErrors($form, xhr.responseJSON && xhr.responseJSON.details);
    }).always(function () { submitting = false; App.setBusy($submit, false); });
  });

  // Edit
  $list.on("click", ".js-edit", function () {
    var leave = leavesById[$(this).data("id")];
    if (!leave) { return; }
    var $f = $("#editForm");
    App.clearFieldErrors($f);
    App.hideAlert($("#editAlert"));
    $f.find('[name="id"]').val(leave.id);
    $.each(FIELDS, function (_i, name) { $f.find('[name="' + name + '"]').val(leave[name]); });
    editModal.show();
  });

  $("#editForm").on("submit", function (event) {
    event.preventDefault();
    var $f = $(this), $btn = $("#saveEditBtn");
    if ($btn.prop("disabled")) { return; }
    App.clearFieldErrors($f);
    App.hideAlert($("#editAlert"));
    var id = $f.find('[name="id"]').val();
    var data = App.formToObject($f, FIELDS);
    if (!checkDates($f, data)) { return; }
    App.setBusy($btn, true, "Saving…");
    App.api("PATCH", "/ajax/leaves/" + encodeURIComponent(id), data).done(function (res) {
      editModal.hide();
      App.toast("Changes saved.");
      refresh(res.leave.id);
    }).fail(function (xhr) {
      App.showAlert($("#editAlert"), App.errorMessage(xhr, "Could not save the changes."));
      App.showFieldErrors($f, xhr.responseJSON && xhr.responseJSON.details);
    }).always(function () { App.setBusy($btn, false); });
  });

  // Cancel
  $list.on("click", ".js-cancel", function () {
    var $btn = $(this), id = $btn.data("id");
    if (!window.confirm("Cancel request #" + id + "? This cannot be undone.")) { return; }
    App.setBusy($btn, true, "Cancelling…");
    App.api("DELETE", "/ajax/leaves/" + encodeURIComponent(id)).done(function () {
      App.toast("Request #" + id + " cancelled.");
      refresh();
    }).fail(function (xhr) {
      App.setBusy($btn, false);
      App.toast(App.errorMessage(xhr, "Could not cancel the request."), "danger");
    });
  });

  $("#statusFilter").on("change", function () { loadList(); });

  refresh();
})(jQuery, window.App);
