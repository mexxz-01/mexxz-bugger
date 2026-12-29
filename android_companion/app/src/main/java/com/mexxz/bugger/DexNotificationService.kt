package com.mexxz.bugger

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification

class DexNotificationService : NotificationListenerService() {
    override fun onListenerConnected() {
        super.onListenerConnected()
        CompanionBridge.start(applicationContext)
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        sbn ?: return
        val extras = sbn.notification.extras ?: return
        val pkg = sbn.packageName ?: return
        if (pkg == packageName) return
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString().orEmpty()
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString().orEmpty()
        if (title.isBlank() && text.isBlank()) return
        CompanionBridge.sendNotification(pkg, title, text)
    }
}
