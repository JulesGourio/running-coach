package fr.julesgourio.coach

import android.app.Application
import fr.julesgourio.coach.engine.Engine
import fr.julesgourio.coach.engine.Notifier
import fr.julesgourio.coach.work.Scheduler

class CoachApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Engine.attach(this)
        Notifier.createChannels(this)
        Scheduler.ensure(this)
    }
}
