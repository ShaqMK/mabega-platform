module "claims" {
  source         = "./bucket"
  name           = var.name
  can_be_emptied = var.can_be_emptied
}
