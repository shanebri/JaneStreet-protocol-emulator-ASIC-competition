# Makefile
# See https://docs.cocotb.org/en/stable/quickstart.html for more info

# defaults
SIM ?= icarus
FST ?= -fst # Use more efficient FST format
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(CURDIR)/../src
PROJECT_SOURCES = project.sv protocol_core.sv pio_subsystem.sv pio_gpio_owner.sv pio_inputs.sv pio_host_bank.sv host_interface.sv pio_pads.sv execution_unit.sv pio_fifo.sv \
                  frontend/pc.sv frontend/instruction_fetch.sv frontend/decoder.sv

ifneq ($(GATES),yes)

# RTL simulation:
SIM_BUILD				= sim_build/rtl
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(PROJECT_SOURCES))
ifeq ($(ENGINE_LINK),yes)
SIM_BUILD = sim_build/engine_link_make
COMPILE_ARGS += -DENGINE_LINK_RTL
endif
ifeq ($(IMEM64),yes)
SIM_BUILD = sim_build/imem64$(if $(filter yes,$(ENGINE_LINK)),_engine_link)_make
COMPILE_ARGS += -DIMEM64_RTL
endif

else

# Gate level simulation:
SIM_BUILD				= sim_build/gl
COMPILE_ARGS    += -DGL_TEST
COMPILE_ARGS    += -DFUNCTIONAL
COMPILE_ARGS    += -DSIM
# Primitive definitions used by the IHP standard-cell simulation models:
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_udp.v
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/verilog/sg13cmos5l_io.v
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_stdcell.v

# this gets copied in by the GDS action workflow
VERILOG_SOURCES += $(CURDIR)/gate_level_netlist.v

endif

# Allow sharing configuration between design and testbench via `include`:
COMPILE_ARGS 		+= -I$(SRC_DIR)

# Include the testbench sources:
VERILOG_SOURCES += $(CURDIR)/tb.v
TOPLEVEL = tb

# List test modules to run, separated by commas and without the .py suffix:
COCOTB_TEST_MODULES = test,test_pio21,test_i2c,test_dual_pio
ifeq ($(ENGINE_LINK),yes)
COCOTB_TEST_MODULES := $(COCOTB_TEST_MODULES),test_engine_link
endif
export PIO_IMEM_ADDR_W := $(if $(filter yes,$(IMEM64)),6,5)
ifeq ($(IMEM64),yes)
COCOTB_TEST_MODULES := $(COCOTB_TEST_MODULES),test_imem64
ifeq ($(ENGINE_LINK),yes)
COCOTB_TEST_MODULES := $(COCOTB_TEST_MODULES),test_imem64_link
endif
endif

# include cocotb's make rules to take care of the simulator setup
include $(shell cocotb-config --makefiles)/Makefile.sim
