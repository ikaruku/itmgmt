import ModuleHub from '../components/ModuleHub'

const DESCRIPTIONS = {
  inventory_master: 'Manage departments, categories, dynamic category fields, models, and VLAN IP subnets.',
  inventory_baseline: 'Track hardware stock movements, upload transaction attachments, and view the model-by-department matrix.',
  inventory_assets: 'Browse and update individual IT assets with delivery quota checks and category-specific columns.',
  inventory_ip: 'Monitor /24 subnet utilization, detect duplicate IPs, and reserve manual IP addresses.',
}

export default function AssetInventory() {
  return (
    <ModuleHub
      parentCode="asset_inventory"
      fallbackTitle="Asset Inventory"
      fallbackIcon="grid"
      intro="Manage IT hardware baseline balances, individual asset records, master catalogs, and IP address usage."
      descriptions={DESCRIPTIONS}
      emptyHint="No Asset Inventory modules are assigned to your account. Ask an administrator for access."
    />
  )
}
