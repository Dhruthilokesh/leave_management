(function ($, App) {
  "use strict";
  var $form = $("#loginForm"), $btn = $("#loginBtn"), $alert = $("#loginAlert");
  var inFlight = false;

  $form.on("submit", function (event) {
    event.preventDefault();
    if (inFlight) { return; }
    App.clearFieldErrors($form);
    App.hideAlert($alert);

    var data = { email: $.trim($("#email").val()), password: $("#password").val() };
    var missing = {};
    if (!data.email) { missing.email = "Enter your work email."; }
    if (!data.password) { missing.password = "Enter your password."; }
    if (!$.isEmptyObject(missing)) { App.showFieldErrors($form, missing); return; }

    inFlight = true;
    App.setBusy($btn, true, "Checking…");
    App.api("POST", "/ajax/login", data).done(function (res) {
      $btn.text("Opening your dashboard…");
      window.location.assign(res.redirect);
    }).fail(function (xhr) {
      inFlight = false;
      App.setBusy($btn, false);
      $("#password").val("").trigger("focus");
      App.showAlert($alert, App.errorMessage(xhr, "Login failed."));
      App.showFieldErrors($form, xhr.responseJSON && xhr.responseJSON.details);
    });
  });
})(jQuery, window.App);
