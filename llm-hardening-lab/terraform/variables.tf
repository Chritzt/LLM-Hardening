
variable "location" {
    default = "hel1"
}

variable "server_type" {
    default = "cpx02"
}

variable "instances" {
    default = 1
}

variable "os_type" {
    default = "ubuntu-24.04"
}

variable "disk_size" {
    default = "20"
}

variable "my_ip" {
    type        = string
    description = "My Home-IP for SSH"
}