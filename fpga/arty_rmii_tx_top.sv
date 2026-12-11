`default_nettype none

module arty_rmii_tx_top #(
    parameter integer DEBOUNCE_CYCLES = 500_000,
    parameter integer BOOT_CYCLES = 500_000,
    parameter integer POLL_CYCLES = 5_000_000
) (
    input wire ref_clk, btn_reset, btn_send, word_mode,
    output wire [1:0] txd,
    output wire tx_en, mdc,
    inout wire mdio,
    output wire [3:0] led
);
    wire clk;
    BUFG clock_buf (.I(ref_clk), .O(clk));

    (* ASYNC_REG = "TRUE" *) reg [3:0] reset_pipe = 4'b1111;
    (* ASYNC_REG = "TRUE" *) reg [1:0] send_sync = 0, mode_sync = 0;
    always @(posedge clk) begin
        reset_pipe <= {reset_pipe[2:0], btn_reset};
        send_sync <= {send_sync[0], btn_send};
        mode_sync <= {mode_sync[0], word_mode};
    end
    wire reset = reset_pipe[3];

    reg [$clog2(DEBOUNCE_CYCLES + 2)-1:0] debounce;
    reg pressed, prev_pressed;
    always @(posedge clk) begin
        if (reset) begin
            debounce <= 0;
            pressed <= 0;
            prev_pressed <= 0;
        end else begin
            prev_pressed <= pressed;
            if (send_sync[1] == pressed) debounce <= 0;
            else if (debounce == DEBOUNCE_CYCLES - 1) begin
                debounce <= 0;
                pressed <= send_sync[1];
            end else debounce <= debounce + 1'b1;
        end
    end

    wire phy_found, link_ready, mdio_out, mdio_oe;
    assign mdio = mdio_oe ? mdio_out : 1'bz;
    rmii_lan8720_link #(.BOOT_CYCLES(BOOT_CYCLES), .POLL_CYCLES(POLL_CYCLES)) link (
        .clk(clk), .reset(reset), .mdio_in(mdio), .mdc(mdc),
        .mdio_out(mdio_out), .mdio_oe(mdio_oe), .phy_found(phy_found), .link_ready(link_ready)
    );

    wire tx_idle, complete, failed;
    wire start = pressed && !prev_pressed && tx_idle && (mode_sync[1] || link_ready);
    rmii_pio_tx transmitter (
        .clk(clk), .reset(reset), .start(start), .send_frame(!mode_sync[1]),
        .ready(tx_idle), .completed(complete), .failed(failed), .tx({tx_en, txd})
    );
    assign led = {failed, complete, link_ready, phy_found};
endmodule

`default_nettype wire
