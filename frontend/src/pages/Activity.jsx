import ModuleHub from '../components/ModuleHub'

const DESCRIPTIONS = {
  daily_activities: 'Plan and track daily work with statuses, assignees, and a calendar view.',
  projects: 'Manage projects with owners, stage timelines, and a calendar view.',
}

export default function Activity() {
  return (
    <ModuleHub
      parentCode="activity"
      fallbackTitle="Activity"
      fallbackIcon="calendar"
      intro="Plan, assign, and track daily activities and projects."
      descriptions={DESCRIPTIONS}
      emptyHint="No activity modules are assigned to your account. Ask an administrator for access."
    />
  )
}
