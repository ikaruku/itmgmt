import ModuleHub from '../components/ModuleHub'

const DESCRIPTIONS = {
  domain: 'Manage Active Directory users, organizational units, security groups, and domain settings.',
}

export default function ItTools() {
  return (
    <ModuleHub
      parentCode="it_tools"
      fallbackTitle="IT Tools"
      fallbackIcon="wrench"
      intro="Central workspace hub for IT administration tools and utilities."
      descriptions={DESCRIPTIONS}
      emptyHint="No child tools are currently active or assigned to your account. Administrators can add tools under IT Tools in Menus."
    />
  )
}
