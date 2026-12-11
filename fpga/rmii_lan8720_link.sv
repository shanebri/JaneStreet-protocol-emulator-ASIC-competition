`default_nettype none

module rmii_lan8720_link #(
    parameter integer MDC_HALF_CYCLES = 25,
    parameter integer BOOT_CYCLES = 500_000,
    parameter integer POLL_CYCLES = 5_000_000
) (
    input wire clk, reset,
    input wire mdio_in,
    output wire mdc, mdio_out, mdio_oe,
    output reg phy_found, link_ready
);
    typedef enum logic [2:0] {ID1, ID2, ADVERTISE, RESTART, STATUS, SPEED} state_t;
    state_t state;
    localparam integer WAIT_MAX = POLL_CYCLES > BOOT_CYCLES ? POLL_CYCLES : BOOT_CYCLES;
    reg [$clog2(WAIT_MAX + 2)-1:0] wait_clocks;
    reg [4:0] address;
    reg pending;
    reg [4:0] register_address;
    reg [15:0] write_data;
    always @* begin
        register_address = 0;
        write_data = 0;
        case (state)
            ID1: register_address = 2;
            ID2: register_address = 3;
            ADVERTISE: begin
                register_address = 4;
                write_data = 16'h0041;  // IEEE 802.3 selector and 10BASE-T full duplex
            end
            RESTART: write_data = 16'h1200;  // Enable and restart auto-negotiation
            STATUS: register_address = 1;
            SPEED: register_address = 31;
            default: ;
        endcase
    end

    wire launch = !pending && wait_clocks == 0;
    wire done, ack;
    wire [15:0] read_data;
    rmii_mdio #(.HALF_CYCLES(MDC_HALF_CYCLES)) management (
        .clk(clk), .reset(reset), .start(launch),
        .write_enable(state == ADVERTISE || state == RESTART),
        .address(address), .register_address(register_address), .write_data(write_data),
        .mdc(mdc), .mdio_in(mdio_in), .mdio_out(mdio_out), .mdio_oe(mdio_oe),
        .done(done), .ack(ack), .read_data(read_data)
    );

    always @(posedge clk) begin
        if (reset) begin
            state <= ID1;
            address <= 1;  // The usual Waveshare PHY strap. Search all 32 addresses.
            wait_clocks <= BOOT_CYCLES;
            pending <= 0;
            phy_found <= 0;
            link_ready <= 0;
        end else begin
            if (wait_clocks != 0) wait_clocks <= wait_clocks - 1'b1;
            if (launch) pending <= 1;
            if (done) begin
                pending <= 0;
                case (state)
                    ID1: begin
                        if (ack && read_data == 16'h0007) state <= ID2;
                        else address <= address + 1'b1;
                    end
                    ID2: begin
                        if (ack && read_data[15:4] == 12'hc0f) begin
                            phy_found <= 1;
                            state <= ADVERTISE;
                        end else begin
                            address <= address + 1'b1;
                            state <= ID1;
                        end
                    end
                    ADVERTISE: state <= RESTART;
                    RESTART: begin
                        link_ready <= 0;
                        wait_clocks <= POLL_CYCLES;
                        state <= STATUS;
                    end
                    STATUS: begin
                        // The link-status bit is latch-low. The next poll sees a recovered link.
                        if (ack && read_data[5] && read_data[2]) state <= SPEED;
                        else begin
                            link_ready <= 0;
                            wait_clocks <= POLL_CYCLES;
                        end
                    end
                    SPEED: begin
                        link_ready <= ack && read_data[12] && read_data[4:2] == 3'b101;
                        wait_clocks <= POLL_CYCLES;
                        state <= STATUS;
                    end
                    default: state <= ID1;
                endcase
            end
        end
    end
endmodule

// IEEE Clause 22 management. The PHY drives read turnaround and data.
module rmii_mdio #(
    parameter integer HALF_CYCLES = 25
) (
    input wire clk, reset, start, write_enable,
    input wire [4:0] address, register_address,
    input wire [15:0] write_data,
    output reg mdc,
    input wire mdio_in,
    output wire mdio_out, mdio_oe,
    output reg done, ack,
    output reg [15:0] read_data
);
    reg [63:0] command;
    reg [5:0] bit_index;
    reg [$clog2(HALF_CYCLES + 1)-1:0] half_count;
    reg active, writing;
    assign mdio_oe = !reset && active && (writing || bit_index > 17);
    assign mdio_out = command[bit_index];

    always @(posedge clk) begin
        if (reset) begin
            mdc <= 0;
            done <= 0;
            ack <= 0;
            read_data <= 0;
            active <= 0;
            writing <= 0;
            command <= 0;
            bit_index <= 0;
            half_count <= 0;
        end else begin
            done <= 0;
            if (!active) begin
                if (start) begin
                    writing <= write_enable;
                    ack <= write_enable;
                    read_data <= 0;
                    command <= {32'hffff_ffff, 2'b01, (write_enable ? 2'b01 : 2'b10),
                                address, register_address, 2'b10, write_data};
                    bit_index <= 63;
                    half_count <= HALF_CYCLES - 1;
                    active <= 1;
                end
            end else if (half_count != 0) half_count <= half_count - 1'b1;
            else begin
                half_count <= HALF_CYCLES - 1;
                mdc <= !mdc;
                if (!mdc) begin
                    if (!writing && bit_index == 16) ack <= !mdio_in;
                    if (!writing && bit_index < 16) read_data <= {read_data[14:0], mdio_in};
                end else if (bit_index != 0) bit_index <= bit_index - 1'b1;
                else begin
                    active <= 0;
                    done <= 1;
                end
            end
        end
    end
endmodule

`default_nettype wire
